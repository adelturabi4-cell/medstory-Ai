from pathlib import Path
import json
import pytest
from medstory.labs import analyze_report, LAB_FIELDS
from medstory.documents import read_document
from scripts.datasets.ocr_labs import PANELS


@pytest.mark.parametrize("name", list(PANELS))
def test_synthetic_lab_ocr(name):
    path = Path("data/synthetic_labs")/f"synthetic_{name}.png"
    if not path.exists():
        pytest.skip("Generate the local OCR fixtures first")
    page = read_document(path.read_bytes(),"en")[0]
    assert page["needs_review"] and "SYNTHETIC" in page["text"]
    items = analyze_report(page["text"])
    assert [item["text"] for item in items] == PANELS[name]
    for item in items:
        assert page["text"][item["start"]:item["end"]] == item["text"]
        assert item["status"] == "unverified_mention"


def test_urine_and_serum_and_missing():
    text = "Urine creatinine 23 mg/dL\nSerum creatinine 0.9 mg/dL\nHbA1c unavailable"
    values = analyze_report(text)
    assert [x["kind"] for x in values] == ["urine_creatinine","creatinine","hba1c"]
    assert values[-1]["text"] == "HbA1c"
    assert analyze_report("سكر الدم ١٢٠ mg/dL")[0]["text"] == "سكر الدم ١٢٠ mg/dL"


def test_lab_source_metadata():
    path = Path("data/nhanes/variables.json")
    if not path.exists():
        pytest.skip("Local NHANES import unavailable")
    meta = json.loads(path.read_bytes())
    assert set(meta)==set(LAB_FIELDS)
    for panel, fields in LAB_FIELDS.items():
        for code in fields:
            assert meta[panel][code]["unit"]
    assert meta["SSTROP_A"]["SSTNTLC"]["codes"]["2"] == "Imputed"
