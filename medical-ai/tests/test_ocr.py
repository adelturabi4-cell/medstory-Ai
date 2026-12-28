"""OCR regressions on fictional reports and deterministic image transforms."""
from pathlib import Path
import sys

from PIL import Image,ImageDraw
import pytest

from medstory.documents import read_document
from medstory.ocr import logical_line, recognize, skew_angle, restore_box
from medstory.laboratory import laboratory
from medstory.clinical import structured

ROOT = Path("data/integration")
SAMPLE = ROOT/"MedStory-Sample-Report.pdf"


def test_native_unchanged():
    p, = read_document(SAMPLE.read_bytes(),"en")
    assert p["method"]=="pdf_text" and "ocr_evidence" not in p
    assert p["ocr_confidence"] is None and not p["needs_review"]


def test_sample_table_and_origins():
    p, = read_document(SAMPLE.read_bytes(),"en",True)
    rows = laboratory(p["text"],1,"ocr",p["layout"])
    assert [(r["name"],r["value"],r["unit"],r["reference_interval"]) for r in rows]==[
        ("HbA1c","8.2","%",["4.0","5.6"]),("Fasting glucose","155","mg/dL",["70","99"]),
        ("Serum creatinine","1.8","mg/dL",["0.7","1.3"]),("eGFR","43","mL/min/1.73 m2",None),
        ("Potassium","4.7","mmol/L",["3.5","5.1"])]
    assert "Clinical follow-up report" in p["text"]
    assert all(r["review_required"] and r["comparison"]=="unavailable" for r in rows)
    e = p["ocr_evidence"]
    assert "low_word_confidence" in e["warnings"]
    assert any("HbAic" in a["raw_text"] for a in e["readings"])
    for reading in e["readings"]:
        for w in reading["words"]:
            assert reading["text"][w["start"]:w["end"]]==w["text"]
            left,top,right,bottom = w["box"]
            assert 0<=left<right<=e["width"] and 0<=top<bottom<=e["height"]
            assert 0<=w["confidence"]<=100


@pytest.mark.skipif(sys.platform!="win32",reason="Windows Arabic OCR pack")
@pytest.mark.parametrize("number,phrase",[(12,"لا توجد سكتة دماغية إقفارية"),
    (13,"احتشاء عضلة القلب"),(14,"ألم خفيف في الكتف"),(16,"لا يوجد تعب"),(17,"عطش منذ شهر")])
def test_recovered_arabic_lines(number,phrase):
    p, = read_document((ROOT/"reports"/f"fictional-{number}.pdf").read_bytes(),"ar")
    assert phrase in p["text"]
    assert p["needs_review"] and p["ocr_confidence"] is None
    assert "confidence_unavailable" in p["ocr_evidence"]["warnings"]


@pytest.mark.skipif(sys.platform!="win32",reason="Windows Arabic OCR pack")
def test_mixed_numeric_disagreement():
    p, = read_document((ROOT/"reports/fictional-20.pdf").read_bytes(),"mixed")
    e = p["ocr_evidence"]
    assert "numeric_disagreement" in e["warnings"]
    assert any("١٢" in r["raw_text"] for r in e["readings"])
    assert any("١٣" in r["raw_text"] for r in e["readings"])
    rows = structured(p["text"],method="ocr",layout=p["layout"])["laboratory"]
    assert [r["value"] for r in rows]==["٣٠","١٣"]
    assert all(r["review_required"] for r in rows)


def test_no_inferred_percent():
    row, = laboratory("السكر التراكمي ٦",method="ocr")
    assert row["unit"] is None and "missing_unit" in row["issues"]


def test_literal_prefix_unit():
    row, = laboratory("HbA1c %7.1",method="ocr")
    assert row["unit"]=="%" and row["value"]=="7.1"
    assert "unit_before_value" in row["issues"] and row["review_required"]


def test_visual_to_logical_order():
    row = [(0,0,10,10,"mg/dL"),(12,0,25,10,"١٢٣"),(30,0,46,10,"الدم"),(48,0,60,10,"سكر")]
    assert [w[4] for w in logical_line(row)]==["سكر","الدم","١٢٣","mg/dL"]


def test_deskew_and_inverse_coordinates():
    image = Image.new("L",(780,480),255)
    draw = ImageDraw.Draw(image)
    for y in (120,190,260,330):
        for x in range(80,680,20):
            draw.rectangle([x,y,x+12,y+14],fill=0)
    angle = skew_angle(image.rotate(2.2,fillcolor=255))
    assert abs(angle+2.2)<.5
    box = restore_box([60,70,130,90],image.size,angle)
    assert box[1]>70 and box[0]<60
    assert restore_box([10,20,30,40],image.size,0)==[10,20,30,40]


def test_unrecognized_numeric_line_is_flagged(monkeypatch):
    from medstory import ocr
    reading = ocr.Reading("fixture","HbAtc 5.8 %","HbAtc 5.8 %",None,[])
    monkeypatch.setattr(ocr,"choose",lambda *args: (reading,[reading]))
    result = recognize(Image.new("L",(200,100),255),"en")
    assert "unparsed_measurement" in result.warnings
    assert result.text=="HbAtc 5.8 %"


def test_blank_scan():
    r = recognize(Image.new("L",(500,300),255),"en")
    assert not r.text.strip() and "empty_ocr" in r.warnings
    assert r.score is None and not r.words
