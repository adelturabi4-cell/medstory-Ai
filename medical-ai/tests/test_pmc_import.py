"""Regression checks for source preservation and review-only annotations."""
import io
import json
from pathlib import Path

import pytest

from medstory.data import tokenizer_for
from medstory.schema import Config, Dataset, partition
from scripts.datasets.import_pmc import DuplicateIndex, load_cadec
from scripts.datasets.pmc_annotations import annotate, review_span
from scripts.datasets.pmc_source import array_items


def test_streamed_json():
    rows = [{"patient": "é" * 1050000}, {"patient": "second"}]
    assert list(array_items(io.StringIO(json.dumps(rows, ensure_ascii=False)))) == rows
    with pytest.raises(ValueError):
        list(array_items(io.StringIO('[{"patient":"abc"}')))


def test_all_labels_and_context():
    text = "Possible ischemic stroke. No severe chest pain for two days radiating to the left arm."
    tokenizer = tokenizer_for("assets/encoder")
    offsets = tokenizer(text,add_special_tokens=False,return_offsets_mapping=True).offset_mapping
    spans, omitted = annotate(text,offsets)
    assert not omitted
    assert {s["label"] for s in spans} == {"condition","location","body_region","pain_severity",
                                           "symptom_type","duration","spread"}
    for s in spans:
        assert text[s["start"]:s["end"]] == s["text"]
        assert review_span(text,s)["review_required"]
    assert "possible" in review_span(text,spans[0])["context_cues"]
    assert "no" in review_span(text,spans[-1])["context_cues"]


def test_no_inferred_condition_or_grade():
    text = "MI. Severe nausea and chest pain. Pain on 5/10/2024."
    tokenizer = tokenizer_for("assets/encoder")
    offsets = tokenizer(text,add_special_tokens=False,return_offsets_mapping=True).offset_mapping
    spans, _ = annotate(text,offsets)
    assert not {"condition","pain_severity","spread"} & {s["label"] for s in spans}


def test_duplicate_index():
    idx = DuplicateIndex()
    text = " ".join("word"+str(i) for i in range(30))
    assert idx.add(text) is None
    assert idx.add(text.upper()) == "exact_duplicate"
    assert idx.add(text+" extra") == "near_duplicate"


def test_manifest_blocks_template_leaks(tmp_path):
    cfg = Config.model_validate_json(Path("configs/pilot.json").read_bytes())
    parts, _ = partition(cfg)
    manifest = {r.group_id:name for name, rows in parts.items() for r in rows}
    path = tmp_path/"groups.json"
    path.write_text(json.dumps(manifest))
    pinned = cfg.model_copy(update={"split_manifest":str(path)})
    assert partition(pinned)[0] == parts
    record = next(r for rows in parts.values() for r in rows if r.template_id)
    manifest[record.group_id] = "test" if manifest[record.group_id] != "test" else "train"
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="template leakage"):
        partition(pinned)


def test_pmc_outputs():
    root = Path("data/external")
    required = (
        "pmc_report.json",
        "pmc_candidates.json",
        "combined_candidates.json",
        "pmc_review.jsonl",
        "pmc_config.json",
        "combined_config.json",
    )
    if not all((root/name).is_file() for name in required):
        pytest.skip("Run the PMC import to generate the complete external review dataset")
    report = json.loads((root/"pmc_report.json").read_bytes())
    pmc = Dataset.model_validate_json((root/"pmc_candidates.json").read_bytes())
    combined = Dataset.model_validate_json((root/"combined_candidates.json").read_bytes())
    assert not pmc.synthetic and not combined.synthetic
    originals = {r.id:r for r in pmc.records}
    assert len(originals) == report["pmc"]["records"]
    cadec, held = load_cadec()
    assert {r.id for r in combined.records} == set(originals) | {r.id for r in cadec}
    assert not held & {r.id for r in combined.records}
    for record in combined.records:
        if record.id in originals:
            assert record == originals[record.id]
    seen = set()
    with (root/"pmc_review.jsonl").open(encoding="utf8") as file:
        for line in file:
            ref = json.loads(line)
            record = originals[ref["record_id"]]
            assert record.group_id == "pmid-"+ref["PMID"]
            assert record.source_id == ref["patient_uid"]
            assert len(record.spans) == len(ref["annotations"])
            for span, info in zip(record.spans,ref["annotations"],strict=True):
                assert info["review_required"] and info["origin"] == "automatic_rules"
                assert span.model_dump(exclude_none=True).items() <= info.items()
            seen.add(record.id)
    assert seen == set(originals)
    owners = {}
    for name in ("pmc","combined"):
        cfg = Config.model_validate_json((root/(name+"_config.json")).read_bytes())
        splits, digest = partition(cfg)
        assert digest == report[name]["sha256"]
        groups = [{r.group_id for r in rows} for rows in splits.values()]
        assert sum(map(len,groups)) == len(set.union(*groups))
        for split, rows in splits.items():
            for r in rows:
                assert owners.setdefault(r.group_id,split) == split
