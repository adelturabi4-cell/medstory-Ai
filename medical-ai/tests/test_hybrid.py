from pathlib import Path
import pytest
from medstory.documents import read_document
from medstory.laboratory import laboratory

SAMPLE = Path("data/integration/MedStory-Sample-Report.pdf")


def test_sample_labs():
    p = read_document(SAMPLE.read_bytes(),"en")[0]
    rows = laboratory(p["text"],1,p["method"],p["layout"])
    assert [(x["name"],x["value"],x["unit"],x["reference_interval"],x["comparison"]) for x in rows] == [
        ("HbA1c","8.2","%",["4.0","5.6"],"above"),
        ("Fasting glucose","155","mg/dL",["70","99"],"above"),
        ("Serum creatinine","1.8","mg/dL",["0.7","1.3"],"above"),
        ("eGFR","43","mL/min/1.73 m2",None,"unavailable"),
        ("Potassium","4.7","mmol/L",["3.5","5.1"],"within")]
    for r in rows:
        assert len(r["cells"])==4
        assert p["text"][r["start"]:r["end"]]==r["text"]


def test_repeated_and_multiline():
    text = "HbA1c\n8.2\n%\n4.0 - 5.6\nHbA1c 5.5% (4.0–5.6)\nPotassium ٤٫٧ mmol/L ٣٫٥–٥٫١"
    rows = laboratory(text)
    assert [r["comparison"] for r in rows]==["above","within","within"]
    assert rows[2]["value"]=="٤٫٧"


@pytest.mark.parametrize("line",["Glucose 100 mg/dL 4–6 mmol/L","HbA1c 7.2% 8–4",
                                 "Glucose 100 70-99","Glucose 100 101 mg/dL 70-99"])
def test_ambiguous_comparisons(line):
    row, = laboratory(line)
    assert row["review_required"] and row["comparison"]=="unavailable"


def test_documented_flag():
    row, = laboratory("Glucose 155 mg/dL 70-99 H")
    assert row["flag"]=="H" and row["comparison"]=="above"
