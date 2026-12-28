"""Regression checks for source integrity, explicit review and complete plans."""
from pathlib import Path
import hashlib
import json
import pytest
from fastapi.testclient import TestClient

from medstory.api import create_app
from medstory.completeness import text_warnings, measurement_warnings, quality, assess
from medstory.clinical import structured
from medstory.documents import read_document
from medstory.gateway import LAB_FIELDS
from medstory.explanations import guarded_generate, ExplanationRequest, validate_explanation
from medstory.planning import PlanningError, VerifiedFacts
from scripts.planning.fixtures import fixture

FROZEN=Path("docs/audit/final_evaluation")

@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as c:
        yield c

def upload(client,uid):
    path=FROZEN/"reports"/(uid+".pdf")
    result=client.post("/v1/documents",files={"file":(path.name,path.read_bytes())},
                    data={"source_id":uid,"mode":"baseline_rules","fact_review":"true"})
    assert result.status_code==200
    return result.json()["data"]

@pytest.mark.parametrize("uid",["FINAL-07","FINAL-09","FINAL-11"])
def test_native_arabic_recovery(uid):
    source=FROZEN/"reports"/(uid+".pdf")
    row=read_document(source.read_bytes())[0]
    assert row["method"]=="ocr" and row["needs_review"]
    assert "broken_arabic_mapping" in row["quality"]["warnings"]
    assert row["quality"]["native_text"]!=row["text"]==row["quality"]["recovered_text"]
    assert row["quality"]["requires_source_review"] and row["ocr_evidence"]["readings"]
    assert any(word in row["text"] for word in ("السكري","القلب","الكلى"))

@pytest.mark.parametrize("text",["رسالة \ufffd","ب\u0001","(cid:50)","ﻋﻄﺶ","تقرير Ǆ","ق ل ب س"])
def test_broken_unicode(text):
    assert text_warnings(text)

def test_rtl_order_and_missing_band():
    words=[(5,5,10,10,"تقرير",0,0,0),(40,5,50,10,"طبي",0,0,1)]
    assert "suspect_rtl_order" in text_warnings("تقرير طبي",words)
    assert "possible_missing_lines" in text_warnings("HbA1c 7 %",bands=[1,2])
    assert not text_warnings("تقرير طبي",list(reversed(words)))

@pytest.mark.parametrize("value,other",[("٤٦","٤٫٦"),("46","4.6"),("132","1.32"),("٤٤","4.4")])
def test_decimal_mismatch(value,other):
    lab=dict(value=value,unit="mg/dL",reference_interval=None)
    assert measurement_warnings(lab,[dict(text=other)])==["possible_missing_decimal"]
    assert lab["value"]==value

def test_lab_only_and_missing_narrative():
    for text,expected in [("Potassium 4.1 mmol/L","lab_only_candidate"),
                          ("Clinical history\nPotassium 4.1 mmol/L","review_required")]:
        page=dict(text=text,method="pdf_text",quality=quality(text),needs_review=False)
        page.update(structured(text))
        assess(page)
        assert page["quality"]["classification"]==expected

def test_decimal_needs_explicit_check(client):
    report=upload(client,"FINAL-12")
    url="/v1/fact-reviews/"+report["review_id"]
    review=client.get(url).json()["data"]
    lab=next(x for x in review["candidates"] if x["measurement"]["name"]=="البوتاسيوم")
    assert lab["measurement"]["value"]=="٤٦"
    assert "possible_missing_decimal" in lab["issues"]
    decision=dict(revision=0,fact_id=lab["fact_id"],action="verified",source_checked=True,checked_fields=sorted(LAB_FIELDS))
    assert client.post(url+"/decisions",json=decision).status_code==422
    assert not client.get("/v1/verified-facts/"+report["review_id"]).json()["data"]["facts"]
    decision.update(action="corrected",correction=dict(value="٤٫٦",unit="mmol/L",reference_interval=None))
    result=client.post(url+"/decisions",json=decision).json()["data"]
    assert result["history"][0]["before"]["measurement"]["value"]=="٤٦"
    assert result["history"][0]["after"]["measurement"]["value"]=="٤٫٦"

def test_publication_gate_and_transcription_reset(client):
    report=upload(client,"FINAL-07")
    url="/v1/fact-reviews/"+report["review_id"]
    review=client.get(url).json()["data"]
    lab=next(x for x in review["candidates"] if x["measurement"])
    decision=dict(revision=0,fact_id=lab["fact_id"],action="verified",source_checked=True,checked_fields=sorted(LAB_FIELDS))
    assert client.post(url+"/decisions",json=decision).status_code==200
    draft=client.post(url+"/story",json={"revision":1}).json()
    assert "INCOMPLETE" in draft["notice"]
    assert client.post(url+"/publication",json={"revision":1}).status_code==422
    source=report["pages"][0]["text"]+"\nلا يوجد صداع"
    request=dict(revision=1,source_checked=True,complete=True,pages=[dict(page=1,text=source)])
    revised=client.post(url+"/source-review",json=request).json()["data"]
    assert revised["source_reviewed"] and revised["source_history"][0]["decisions"]
    assert revised["source_history"][0]["before"]["pages"][0]["quality"]["native_text"]
    assert not revised["history"] and not any(x["state"]=="verified" for x in revised["candidates"])
    assert client.post(url+"/source-review",json=request).status_code==409
    assert client.post(url+"/publication",json={"revision":2}).status_code==422
    for i,fact in enumerate(revised["candidates"],2):
        action="verified" if fact["measurement"] else "rejected"
        payload=dict(revision=i,action=action,fact_id=fact["fact_id"],source_checked=True)
        if fact["measurement"]:payload["checked_fields"]=sorted(LAB_FIELDS)
        assert client.post(url+"/decisions",json=payload).status_code==200
    result=client.post(url+"/publication",json={"revision":2+len(revised["candidates"])})
    assert result.status_code==200
    assert result.json()["data"]["scenes"][0]["source_references"][0]["method"]=="transcription"

def test_incomplete_page_must_be_corrected(client):
    report=upload(client,"FINAL-11")
    url="/v1/fact-reviews/"+report["review_id"]
    request=dict(revision=0,source_checked=True,complete=True,pages=[dict(page=1,text="رسالة \ufffd")])
    assert client.post(url+"/source-review",json=request).status_code==422
    assert client.post(url+"/source-review",json={**request,"pages":[]}).status_code==422

def test_full_fallback_when_model_omits_evidence():
    snapshot,_=fixture("english")
    def fake(snapshot,req):
        from medstory.explanations import generate
        return generate(snapshot,req,lambda *args:{"content":"{}"})
    result=guarded_generate(snapshot,ExplanationRequest(revision=1),fake)
    assert result.video_plan.strategy=="template_fallback"
    assert all(c.result=="template_fallback" for c in result.checks)
    validate_explanation(result,snapshot)
    result.video_plan.scenes[0].source_references=[]
    with pytest.raises(PlanningError):
        validate_explanation(result,snapshot)

def test_nested_anatomy_and_shortened_concepts():
    from medstory.planning import anchored_plan,PlanningRequest
    from medstory.explanations import alternatives
    record=json.loads(Path("docs/audit/acceptance/DEMO-EN-021.json").read_text("utf8"))
    snapshot=VerifiedFacts.model_validate(record["verified_facts"])
    plan=anchored_plan(snapshot,PlanningRequest(revision=snapshot.revision))
    assert {k for s in plan.scenes for k in s.patient_fact_ids}=={x.fact_id for x in snapshot.facts}
    for row in plan.scenes:
        if row.scene_type=="disease_mechanism":
            assert alternatives(row,snapshot,"en")==[row.narration_en]
            assert alternatives(row,snapshot,"ar")==[row.narration_ar]

@pytest.mark.parametrize("text,expected",[("اشتباه باحتشاء عضلة القلب","uncertain"),
    ("تاريخ مرضي سابق لاحتشاء دماغي","historical"),("Established type 2 diabetes mellitus.","documented"),
    ("Active problems\nChronic kidney disease and type 2 diabetes mellitus.","documented")])
def test_explicit_assertions(text,expected):
    conditions=structured(text)["condition_mentions"]
    assert conditions and all(c["assertion"]==expected for c in conditions)
