import json
from pathlib import Path
import pytest
import jsonschema
from medstory.schema import Config, partition, split_units, Dataset
from medstory.evidence import metrics, baseline
from medstory.api import create_app
from test_api import requests_for


def test_grouping_and_duplicates():
    dataset = Dataset.model_validate_json(Path("data/synthetic.json").read_bytes())
    cfg = Config.model_validate_json(Path("configs/smoke.json").read_bytes())
    parts, _ = partition(cfg)
    units = split_units(dataset.records)
    owners = {}
    for name, records in parts.items():
        for record in records:
            assert owners.setdefault(units[record.group_id], name) == name
    dataset.records[1].text = dataset.records[0].text.upper()
    dataset.records[1].spans = []
    dataset.records[1].group_id = dataset.records[0].group_id
    with pytest.raises(ValueError, match="duplicate"):
        Dataset.model_validate(dataset.model_dump())


def test_manual_metrics():
    records = Dataset.model_validate_json(Path("data/synthetic.json").read_bytes()).records
    row = records[0]
    pred = [row.spans[0].model_dump(), dict(label="location", start=0, end=1)]
    scores = metrics([row], [pred])
    assert scores["micro"]["precision"] == .5
    assert scores["micro"]["recall"] == 1/6
    assert scores["micro"]["f1"] == .25
    assert scores["macro"]["f1"] == 1/6
    assert scores["errors"]["missed"] == 5 and scores["errors"]["spurious"] == 1


@pytest.mark.parametrize("path", ["health", "v1/conditions", "v1/symptoms", "v1/timeline",
                                  "v1/documents", "v1/explain", "v1/video-script"])
def test_contract(path, tmp_path):
    client = requests_for(create_app(tmp_path))
    route = "/" + path
    source = dict(source_id="x", source_kind="document", text="Possible CKD.")
    payload = dict(sources=[dict(source, confirmed=True)], language="en")
    args = {"json":payload}
    if path.endswith("timeline"):
        args = {"json":{"sources":[source]}}
    if path.endswith("symptoms"):
        args = {"json":dict(source_id="p", text="Weakness.", mode="baseline_rules")}
    if path.endswith("documents"):
        import pymupdf
        with pymupdf.open() as doc:
            doc.new_page().insert_text((40,50), "No ischemic stroke.")
            args = dict(files={"file":("x.pdf",doc.tobytes())}, data={"source_id":"x"})
    if path in ("health","v1/conditions"):
        args = {}
    spec = json.loads(Path("docs/openapi.json").read_bytes())
    method = "post" if args else "get"
    for body, code in [(args,200), ({"json":{}},422 if args else 405),
                       ({"json":{"sources":None,"text":123}},422 if args else 405)]:
        res = client(route, **body)
        assert res.status_code == code
        if code == 405:
            assert res.json()["error"]["code"] == "method_not_allowed"
            continue
        schema = spec["paths"][route][method]["responses"][str(code)]["content"]["application/json"]["schema"]
        jsonschema.validate(res.json(), dict(schema, components=spec["components"]))


def test_reject_numeric_confirmation(tmp_path):
    client = requests_for(create_app(tmp_path))
    source = dict(source_id="a",source_kind="patient",text="Pain", confirmed=1)
    assert client("/v1/explain",json=dict(sources=[source],language="en")).status_code == 422


def test_arabic_and_english_source_integrity():
    for text in ("ألم في الصدر ٤/١٠", "No ischemic stroke.", "Possible T2D.", "CKD. Heart attack."):
        for span in baseline(text):
            assert text[span["start"]:span["end"]] == span["text"]
            assert span["status"] == "unverified_mention"
