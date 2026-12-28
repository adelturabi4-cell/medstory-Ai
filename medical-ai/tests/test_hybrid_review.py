from pathlib import Path
import pymupdf
import pytest
from fastapi.testclient import TestClient
from medstory.api import create_app
from medstory.clinical import structured
from medstory.documents import read_document, ocr_ready
from medstory.laboratory import laboratory

SAMPLE = Path("data/integration/MedStory-Sample-Report.pdf")


def test_sample_relations():
    page = read_document(SAMPLE.read_bytes(),"en")[0]
    data = structured(page["text"],layout=page["layout"])
    assert [m["assertion"] for m in data["condition_mentions"]]==[
        "documented","documented","uncertain","uncertain"]
    assert [(o["symptom"]["text"],o["assertion"]) for o in data["clinical_observations"]]==[
        ("fatigue","documented"),("tingling","documented"),("burning pain","documented"),
        ("chest pain","negated"),("shortness of breath","negated")]
    for o,expected in zip(data["clinical_observations"],[
        (None,"for three weeks",None,None),("both feet","for ten days",None,None),
        ("soles of both feet","for five days","Mild","3/10")]):
        assert tuple(o[key]["text"] if o[key] else None for key in
                     ("location","duration","severity","pain_score"))==expected
        assert not o["review_required"]


@pytest.mark.parametrize("text,status",[
    ("Prior ischemic stroke.","historical"),
    ("Father has chronic kidney disease.","family_history"),
    ("Possible myocardial infarction.","uncertain"),
    ("Confirmed type 2 diabetes.","documented"),
    ("No heart attack.","negated"),
    ("CKD.","unknown"),
    ("لا توجد نوبة قلبية.","negated"),
    ("تاريخ عائلي من مرض الكلى المزمن.","family_history"),
    ("يمكن نوبة قلبية.","uncertain"),
    ("تم توثيق السكتة الدماغية الإقفارية.","documented"),
    ("No confirmed myocardial infarction.","uncertain"),
])
def test_condition_scope(text,status):
    assert structured(text)["condition_mentions"][0]["assertion"]==status


def test_clauses():
    result = structured("No fatigue but reports dizziness. ما عندي وجع بالصدر، بس عندي دوخة.")
    assert [o["assertion"] for o in result["clinical_observations"]]==[
        "negated","documented","negated","documented"]


def test_unknown_neural_and_header():
    text = "Clinical follow-up report\nDATA\nPatient reports formication."
    neural = [dict(start=text.index(quote),end=text.index(quote)+len(quote),
                   text=quote,label="symptom_type",flags=[]) for quote in ("rt","TA","formication")]
    assert [m["text"] for m in structured(text,neural)["mentions"]]==["formication"]


def test_imaging_name_is_not_a_symptom_location():
    proposed = [dict(start=0,end=5,text="Brain",label="location",flags=[])]
    assert not structured("Brain CT requested.",proposed)["mentions"]


def test_ambiguous_duration():
    obs = structured("Fatigue and dizziness for seven days.")["clinical_observations"]
    assert obs[1]["review_required"]


def test_radiation():
    obs, = structured("Chest pain 6/10 radiating to the left arm.")["clinical_observations"]
    assert obs["location"]["text"]=="Chest"
    assert obs["spread"]["text"]=="radiating to the left arm"


def test_mixed_language():
    lab, = laboratory("سكر الدم ١٢٣ ملغ/دل ٧٠–٩٩ مرتفع")
    assert (lab["value"],lab["unit"],lab["flag"],lab["comparison"])==("١٢٣","ملغ/دل","مرتفع","above")


@pytest.mark.parametrize("scan",[False,True])
def test_fictional_table(scan):
    if scan and not ocr_ready():
        pytest.skip("No OCR runtime")
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for i,row in enumerate([("Test","Value","Unit","Range"),("Glucose","124","mg/dL","70-99"),
                                ("Glucose","83","mg/dL","70-99")]):
            for x,word in zip((30,180,280,400),row):
                page.insert_text((x,80+i*48),word,fontsize=18)
        result = read_document(pdf.tobytes(),"en",scan)[0]
    rows = laboratory(result["text"],method=result["method"],rows=result["layout"])
    assert [r["value"] for r in rows]==["124","83"]
    assert all(r["unit"]=="mg/dL" and r["reference_interval"]==["70","99"] for r in rows)
    assert all(r["review_required"]==scan for r in rows)


def test_review_safety():
    with TestClient(create_app()) as client:
        text = "Confirmed CKD. No heart attack. Glucose 91 mg/dL."
        c = dict(start=10,text="CKD",label="condition",assertion="historical")
        src = dict(source_id="demo",page=1,text=text,confirmed=True,source_kind="document",corrections=[c])
        def script():
            return client.post("/v1/video-script",json=dict(sources=[src],language="en"))
        scene = script().json()["data"]["scenes"][0]
        assert scene["source"]["quote"]==text and not scene["educational_definitions"]
        assert scene["corrections"][0]["assertion"]=="historical"
        c.update(start=18,text="heart attack",assertion="documented")
        scene = script().json()["data"]["scenes"][0]
        assert "conflicting_assertion" in scene["warnings"]
        assert [m["condition_id"] for m in scene["educational_definitions"]]==["ckd"]
        src["text"] = "Edited "+text
        assert script().status_code==422
