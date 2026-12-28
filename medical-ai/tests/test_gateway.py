"""Known failures and gateway boundary tests. Do not rewrite the frozen evaluation."""
from copy import deepcopy
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pymupdf
import pytest

from medstory.api import create_app
from medstory.clinical import structured
from medstory.evidence import postprocess
from medstory.gateway import LAB_FIELDS, Gateway, Decision
from fastapi import HTTPException

OLD = Path("docs/audit/extraction_verification")


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as c:
        yield c


def document(client,lines):
    with pymupdf.open() as doc:
        p = doc.new_page()
        for index,line in enumerate(lines):
            p.insert_text((50,70+40*index),line,fontsize=15)
        pdf = doc.tobytes()
    r = client.post("/v1/documents",files={"file":("test.pdf",pdf)},
                    data={"source_id":"fictional","mode":"baseline_rules","fact_review":"true"})
    assert r.status_code==200
    return r.json()["data"]["review_id"]


def review(client,token):
    return client.get("/v1/fact-reviews/"+token).json()["data"]


def facts(client,token):
    return client.get("/v1/verified-facts/"+token).json()["data"]["facts"]


def decide(client,token,fact_id,revision,action="verified",**fields):
    body = dict(revision=revision,fact_id=fact_id,action=action,source_checked=True)
    body.update(fields)
    return client.post("/v1/fact-reviews/"+token+"/decisions",json=body)


def script(client,token,revision):
    return client.post("/v1/fact-reviews/"+token+"/video-script",
                       json=dict(revision=revision,language="en"))


def test_negation_cue_from_frozen_candidate():
    page = json.loads((OLD/"verify-07.json").read_bytes())["data"]["pages"][0]
    candidate = next(x for x in page["mentions"] if x["text"]=="Denies")
    accepted,rejected = postprocess(page["text"],[candidate])
    assert not accepted and rejected[0]["reason"]=="negation_cue_only"
    result = structured(page["text"],[candidate])
    assert not any(m["text"]=="Denies" for m in result["mentions"])
    assert next(m for m in result["mentions"] if m["text"]=="nausea")["assertion"]=="negated"


@pytest.mark.parametrize("cue",["denies","Denied","DENY"])
def test_negation_cues_do_not_remove_unfamiliar_symptom(cue):
    text = cue+" formication."
    proposals = [dict(label="symptom_type",text=w,start=text.index(w),end=text.index(w)+len(w),
                      confidence=.68) for w in (cue,"formication")]
    accepted,_ = postprocess(text,proposals)
    assert [m["text"] for m in accepted]==["formication"]
    assert structured(text,accepted)["mentions"][0]["assertion"]=="negated"


@pytest.mark.parametrize("text,expected",[
    ("سكتة دماغية إقفارية سابقة","historical"),
    ("احتشاء عضلة القلب سابقاً","historical"),
    ("تاريخ مرضي سابق\nمرض الكلى المزمن","historical"),
    ("لا توجد نوبة قلبية سابقة","negated"),
    ("اشتباه في نوبة قلبية سابقة","uncertain"),
    ("تاريخ عائلي من نوبة قلبية سابقة","family_history")])
def test_arabic_history_and_scope(text,expected):
    mention, = structured(text)["condition_mentions"]
    assert mention["assertion"]==expected


def test_no_automatic_acceptance_or_stale_decision(client):
    token = document(client,["Confirmed CKD.","Fatigue for three days.","Possible heart attack."])
    records = {f["text"]:f for f in review(client,token)["candidates"]}
    assert not facts(client,token) and script(client,token,0).status_code==422
    symptom = records["Fatigue"]["fact_id"]
    duration = records["for three days"]["fact_id"]
    assert decide(client,token,duration,0).status_code==422
    assert decide(client,token,symptom,0,source_checked=False).status_code==422
    assert decide(client,token,symptom,0).status_code==200
    assert [f["text"] for f in facts(client,token)]==["Fatigue"]
    assert decide(client,token,duration,0).status_code==409
    assert decide(client,token,records["heart attack"]["fact_id"],1).status_code==422
    assert decide(client,token,duration,1).status_code==200
    assert script(client,token,1).status_code==409
    scene, = script(client,token,2).json()["data"]["scenes"]
    assert scene["narration"]=="Fatigue · for three days"
    assert decide(client,token,symptom,2,"rejected").status_code==200
    assert not facts(client,token) and script(client,token,3).status_code==422


def test_ambiguous_associations_and_unresolved_conditions(client):
    token = document(client,["Fatigue and dizziness for five days.","Family history of CKD."])
    rows = review(client,token)["candidates"]
    symptom = next(f for f in rows if f["text"]=="dizziness")
    assert decide(client,token,symptom["fact_id"],0).status_code==200
    for f in rows:
        if f["label"] in ("duration","condition"):
            assert f["blocked"] and decide(client,token,f["fact_id"],1).status_code==422
    assert script(client,token,1).json()["data"]["scenes"][0]["narration"]=="dizziness"


def test_historical_and_negated_do_not_become_current(client):
    token = document(client,["Prior CKD.","Denies nausea.","Reports fatigue."])
    rows = review(client,token)["candidates"]
    for i,f in enumerate(rows):
        assert decide(client,token,f["fact_id"],i).status_code==200
    assert {f["assertion"] for f in facts(client,token)}=={"historical","negated","documented"}
    assert [s["narration"] for s in script(client,token,3).json()["data"]["scenes"]]==["fatigue"]


def test_missing_reference_interval_preserved(client):
    token = document(client,["eGFR 43 mL/min/1.73 m2","Potassium 4.7 mmol/L"])
    lab,other = review(client,token)["candidates"]
    assert decide(client,token,lab["fact_id"],0,checked_fields=sorted(LAB_FIELDS)).status_code==200
    assert decide(client,token,other["fact_id"],1,"rejected").status_code==200
    only, = facts(client,token)
    assert only["measurement"]["reference_interval"] is None
    assert only["measurement"]["value"]=="43"
    assert "Potassium" not in script(client,token,2).text


@pytest.mark.parametrize("bad",[
    dict(value="4,4"),dict(value="4.4 mg"),dict(unit="unknown"),
    dict(reference_interval=["5.1","3.5"]),dict(reference_interval=["3.5","5.1"],reference_unit="mg/dL")])
def test_inconsistent_lab_corrections(client,bad):
    token = document(client,["Potassium 4.7 mmol/L"])
    correction = dict(value="4.4",unit="mmol/L",reference_interval=None)
    correction.update(bad)
    assert decide(client,token,"f1",0,"corrected",correction=correction,
                  checked_fields=sorted(LAB_FIELDS)).status_code==422
    assert not facts(client,token)


def test_frozen_ocr_decimal_correction():
    report = json.loads((OLD/"verify-12.json").read_bytes())["data"]
    original = deepcopy(report)
    store = Gateway()
    token = store.start(report,"a"*64)
    lab = next(f for f in store.review(token).candidates if f.measurement and f.measurement.name=="البوتاسيوم")
    assert lab.state=="requires_review" and lab.measurement.value=="٤٤"
    assert "numeric_disagreement" in lab.issues
    assert not store.verified(token).facts
    with pytest.raises(HTTPException,match="Check every lab field"):
        store.review(token,Decision(revision=0,fact_id=lab.fact_id,action="verified",source_checked=True))
    decision = Decision(revision=0,fact_id=lab.fact_id,action="corrected",source_checked=True,
                        checked_fields=sorted(LAB_FIELDS),
                        correction=dict(value="٤٫٤",unit="mmol/L",reference_interval=None))
    audit = store.review(token,decision)
    assert audit.report==original and report==original
    assert audit.history[0].before.measurement.value=="٤٤"
    assert audit.history[0].after.measurement.value=="٤٫٤"
    only, = store.verified(token).facts
    assert only.state=="corrected" and only.measurement.value=="٤٫٤"
    assert "٤٤" not in store.verified(token).model_dump_json()


def test_correction_and_rejection_history(client):
    token = document(client,["Potassium 44 mmol/L"])
    field = dict(checked_fields=sorted(LAB_FIELDS))
    assert decide(client,token,"f1",0,"corrected",correction=dict(
        value="4.4",unit="mmol/L",reference_interval=None),**field).status_code==200
    scene, = script(client,token,1).json()["data"]["scenes"]
    assert scene["narration"]=="Potassium 4.4 mmol/L"
    assert decide(client,token,"f1",1,"rejected").status_code==200
    assert not facts(client,token)
    assert len(review(client,token)["history"])==2
    assert decide(client,token,"f1",2,**field).status_code==422


def test_no_client_fact_injection(client):
    token = document(client,["Confirmed CKD."])
    assert decide(client,token,"f1",0,text="Invented").status_code==422
    assert decide(client,token,"f1",0,source_checked=1).status_code==422
    assert decide(client,token,"f99",0).status_code==422
    assert client.get("/v1/verified-facts/absent").status_code==404
    assert not facts(client,token)
