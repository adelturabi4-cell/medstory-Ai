"""Isolated fictional unit fixtures only. Never submit reviewer decisions to the demo."""
from collections import Counter
from pathlib import Path
import json

import pytest
from fastapi.testclient import TestClient

from medstory.api import create_app
from medstory.conditions import CATALOG
from medstory.gateway import SourceRef, VerifiedFact, VerifiedFacts, Measurement
from medstory.knowledge import index
from medstory.planning import PlanningRequest, PlanningError, VideoPlan, plan, understand, validate

REQ = PlanningRequest(revision=1)


def fact(n,label,text,assertion="documented",cid=None,parent=None,measurement=None):
    return VerifiedFact(fact_id="f"+str(n),label=label,text=text,condition_id=cid,
                        symptom_id=parent,measurement=measurement,assertion=assertion,state="verified",
                        source=SourceRef(source_id="fictional-unit",page=1,start=n*100,end=n*100+20,
                                         method="pdf_text",document_sha256="f"*64))


def snapshot(*facts):
    return VerifiedFacts(review_id="isolated-test",revision=1,facts=list(facts))


def lab(n,name,value,unit,interval=None,qualifier=None):
    return fact(n,"laboratory",None,None,measurement=Measurement(name=name,value=value,unit=unit,
        reference_interval=interval,reference_unit=None,qualifier=qualifier,flag=None))


@pytest.mark.parametrize("cid",list(CATALOG))
@pytest.mark.parametrize("language",["ar","en"])
def test_each_confirmed_condition(cid,language):
    record = snapshot(fact(1,"condition",CATALOG[cid]["name"][language],cid=cid))
    result = plan(record,REQ)
    assert [s.scene_type for s in result.scenes]==["documented_condition","organ_function","disease_mechanism"]
    assert {e.id for e in result.evidence}=={cid+"."+k for k in ("function","definition","mechanism")}
    assert all(s.source_references or s.medical_evidence_ids for s in result.scenes)
    assert all(s.narration_ar and s.narration_en and s.review_status=="requires_review" for s in result.scenes)
    assert result.scenes[0].patient_fact_ids==["f1"] and not result.scenes[0].anatomical_targets
    assert all(s.anatomical_targets for s in result.scenes[1:])


def test_multi_condition_patient_and_labs():
    record = snapshot(fact(1,"condition","Type 2 diabetes mellitus",cid="t2d"),
                      fact(2,"condition","مرض الكلى المزمن",cid="ckd"),
                      fact(3,"symptom_type","fatigue"),fact(4,"duration","for three weeks",parent="f3"),
                      lab(5,"HbA1c","8.2","%",["4.0","5.6"]),lab(6,"eGFR","43","mL/min/1.73 m2"),
                      fact(7,"event_date","2025-11-18",None),
                      fact(8,"follow_up","Review the recorded laboratory results with the treating clinician.",None))
    output = plan(record,REQ)
    assert len(output.scenes)==13
    assert [s.comparison for s in output.scenes if s.scene_type=="laboratory"]==["above","unavailable"]
    assert output.scenes[-1].scene_type=="follow_up"
    assert "2025-11-18" in understand(record).summary.ar
    assert Counter(k for s in output.scenes for k in s.patient_fact_ids)==Counter(f.fact_id for f in record.facts)
    assert len({s.scene_id for s in output.scenes})==13


@pytest.mark.parametrize("value,bounds,qualifier,comparison",[
    ("٤٫٤",["٣٫٥","٥٫١"],None,"within"),("٤٫٤",None,None,"unavailable"),
    ("3.1",["3.5","5.1"],None,"below"),("5.1",["3.5","5.1"],None,"within"),
    ("4.2",["3.5","5.1"],"<","unavailable")])
def test_measurement_consistency(value,bounds,qualifier,comparison):
    record = snapshot(lab(1,"البوتاسيوم",value,"mmol/L",bounds,qualifier))
    result = plan(record,REQ)
    row = result.scenes[0]
    assert row.comparison==comparison
    for text in (row.narration_en,row.narration_ar):
        assert value+" mmol/L" in text
        assert all(number in text for number in bounds or [])
    assert not any(s.scene_type=="documented_condition" for s in result.scenes)


def test_history_and_negation_have_no_disease_animation():
    data = snapshot(fact(1,"condition","ischemic stroke","historical","ischemic_stroke"),
                    fact(2,"condition","heart attack","negated","myocardial_infarction"),
                    fact(3,"symptom_type","nausea","negated"))
    result = plan(data,REQ)
    assert [s.scene_type for s in result.scenes]==["history","negation","negation"]
    assert not result.evidence and not any(s.anatomical_targets for s in result.scenes)


@pytest.mark.parametrize("status",["unknown","uncertain","family_history"])
def test_unresolved_assertions_fail_closed(status):
    with pytest.raises(PlanningError):
        plan(snapshot(fact(1,"condition","CKD",status,"ckd")),REQ)


@pytest.mark.parametrize("bad",[[],[0,0,0],["0",1,2],[1,0,2],[0,1,3],{"diagnosis":"invented"},
                                  [True,False,2],None])
def test_incorrect_selector_has_safe_fallback(bad):
    input_data = snapshot(fact(1,"condition","CKD",cid="ckd"))
    result = plan(input_data,PlanningRequest(revision=1,strategy="local"),lambda _:bad)
    assert result.strategy=="template_fallback"
    assert result.scenes==plan(input_data,REQ).scenes


@pytest.mark.parametrize("key,new",[
    ("patient_fact_ids",["f99"]),("medical_evidence_ids",["made-up"]),
    ("narration_en","Unverified stage 4 kidney disease"),("narration_ar","تحتاج إلى دواء"),
    ("anatomical_targets",["mesh_001"]),("on_screen_text",{"en":"99","ar":"99"}),
    ("comparison","above"),("source_references",[])])
def test_schema_valid_fabrications_rejected(key,new):
    record = snapshot(lab(1,"Glucose","94","mg/dL",["70","99"]))
    data = plan(record,REQ).model_dump()
    data["scenes"][0][key] = new
    with pytest.raises(PlanningError):
        validate(VideoPlan.model_validate(data),understand(record))


def test_unlinked_and_unapproved_data_are_ineligible():
    with pytest.raises(PlanningError):
        plan(snapshot(fact(2,"duration","for two days",parent="f1")),REQ)
    with pytest.raises(PlanningError):
        plan(snapshot(fact(1,"follow_up","Start an invented medication.",None)),REQ)
    with pytest.raises(PlanningError):
        plan(snapshot(),REQ)


def test_no_raw_fact_submission_or_empty_review(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        path = Path("data/integration/MedStory-Sample-Report.pdf")
        upload = client.post("/v1/documents",files={"file":(path.name,path.read_bytes())},
                             data={"source_id":"demo","fact_review":True,"mode":"baseline_rules"})
        token = upload.json()["data"]["review_id"]
        base = "/v1/fact-reviews/"+token
        candidates = client.get(base).json()["data"]["candidates"]
        assert {f["label"] for f in candidates}>={"follow_up","event_date"}
        for suffix in ("understanding","video-plan"):
            assert client.post(base+"/"+suffix,json={"revision":0}).status_code==422
            assert client.post(base+"/"+suffix,json={"revision":1}).status_code==409
            assert client.post(base+"/"+suffix,json={"revision":0,"facts":[{"text":"CKD"}]}).status_code==422


def test_evidence_sources_present():
    assert len(index())==24
    assert all("coronary_artery_disease."+suffix in index() for suffix in ("definition","function","mechanism"))
    assert all(card.excerpt and card.locator and card.url.startswith("https://") for card in index().values())
