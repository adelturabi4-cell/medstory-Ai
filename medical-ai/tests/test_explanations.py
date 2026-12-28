"""Fictional contract and adversarial tests. Never submit human decisions."""
from pathlib import Path
import json

from fastapi.testclient import TestClient
import pytest

from medstory.api import create_app
from medstory.explanations import (ExplanationRequest, generate, validate_explanation,
                                   alternatives)
from medstory.planning import PlanningError, PlanningRequest, plan
from scripts.planning.fixtures import fixture


def model_for(record,mutate=None):
    baseline = plan(record,PlanningRequest(revision=record.revision))
    rows = iter((scene,lang) for scene in baseline.scenes for lang in ("en","ar"))
    def model(prompt,grammar,max_tokens):
        scene,lang = next(rows)
        choice = alternatives(scene,record,lang)[-1]
        payload = dict(patient_fact_ids=scene.patient_fact_ids,medical_evidence_ids=scene.medical_evidence_ids,
                       text=choice,transition="")
        if mutate:
            mutate(payload,scene,lang)
        return dict(content=json.dumps(payload,ensure_ascii=False))
    return model


@pytest.mark.parametrize("name",["english","arabic","stroke","lab_only"])
def test_constrained_replay_and_template_unchanged(name):
    record,_ = fixture(name)
    baseline = plan(record,PlanningRequest(revision=1))
    result = generate(record,ExplanationRequest(revision=1),model_for(record))
    assert all(c.result=="accepted" for c in result.checks)
    assert result.video_plan.evidence==baseline.evidence
    assert [s.patient_fact_ids for s in result.video_plan.scenes]==[s.patient_fact_ids for s in baseline.scenes]
    assert plan(record,PlanningRequest(revision=1))==baseline
    validate_explanation(result,record)


@pytest.mark.parametrize("bad",[
    {"patient_fact_ids":["f100"]},{"medical_evidence_ids":["bogus"]},
    {"text":"The patient has stage 4 kidney disease."},{"text":"Your kidneys are damaged."},
    {"text":"You should take medication."},{"text":"Your symptoms are caused by diabetes."},
    {"text":"92 mg/dL is normal."},{"text":"Fasting glucose — 29 mg/dL. No reference interval was provided."},
    {"text":"سكر الدم الصائم — 92 mmol/L. لم يُذكر مجال مرجعي."},
    {"transition":"You need treatment now."},{"unknown":True}])
def test_invalid_prose_or_ids_never_released(bad):
    record,_ = fixture("lab_only")
    baseline = plan(record,PlanningRequest(revision=1))
    def replace(payload,scene,lang):
        if scene.scene_id=="scene-01":
            payload.update(bad)
    result = generate(record,ExplanationRequest(revision=1,mode="free"),model_for(record,replace))
    assert all(x.result=="template_fallback" for x in result.checks[:2])
    assert result.video_plan.scenes[0]==baseline.scenes[0]


@pytest.mark.parametrize("raw",["bad json","{}","[]",'{"patient_fact_ids":[],"patient_fact_ids":[]}'])
def test_invalid_output_reverts_to_default(raw):
    record,_ = fixture("stroke")
    result = generate(record,ExplanationRequest(revision=1),lambda *args:dict(content=raw))
    assert result.video_plan.scenes==plan(record,PlanningRequest(revision=1)).scenes
    assert all(c.result=="template_fallback" for c in result.checks)


def test_model_only_sees_selected_facts_and_evidence():
    record,_ = fixture("english")
    prompts = []
    def capture(prompt,*rest):
        prompts.append(prompt)
        raise RuntimeError("offline")
    generate(record,ExplanationRequest(revision=1,mode="free"),capture)
    assert "Type 2 diabetes mellitus" in prompts[0]
    assert "chronic kidney disease" not in prompts[0] and "fatigue" not in prompts[0]
    assert "source_id" not in prompts[0] and "document_sha256" not in prompts[0]
    assert "test-fixture" not in prompts[0]
    assert "t2d.function" in prompts[2] and "chronic kidney disease" not in prompts[2]
    assert "نوبة قلبية" not in "".join(prompts)


def test_tampered_scene_rejected():
    record,_ = fixture("arabic")
    result = generate(record,ExplanationRequest(revision=1),model_for(record))
    result.video_plan.scenes[0].narration_ar="بدأ تلف عضلة القلب."
    with pytest.raises(PlanningError):
        validate_explanation(result,record)


def test_transition_accepted_only_for_matching_context():
    record,_ = fixture("lab_only")
    def bridge(payload,scene,lang):
        if scene.scene_type=="lab_education":
            payload["transition"]="What does this test measure?" if lang=="en" else "ماذا يقيس هذا الفحص؟"
    result = generate(record,ExplanationRequest(revision=1),model_for(record,bridge))
    assert result.video_plan.scenes[1].narration_en.startswith("What does this test measure?")
    assert result.video_plan.scenes[1].narration_ar.startswith("ماذا يقيس هذا الفحص؟")


def test_summary_cannot_be_tampered():
    record,_ = fixture("english")
    result = generate(record,ExplanationRequest(revision=1),model_for(record))
    assert {x.scene_id for x in result.summary}=={s.scene_id for s in result.video_plan.scenes if s.patient_fact_ids}
    result.summary[0].en="A different disease"
    with pytest.raises(PlanningError,match="Unsupported summary"):
        validate_explanation(result,record)


def test_admitted_alternative_must_preserve_expected_ids():
    record,_ = fixture("arabic")
    result = generate(record,ExplanationRequest(revision=1),model_for(record))
    row = next(x for x in result.video_plan.scenes if x.scene_type=="laboratory")
    assert "٤٫٤ mmol/L" in row.narration_ar and "٣٫٥–٥٫١" in row.narration_en
    row.patient_fact_ids=["f1"]
    with pytest.raises(PlanningError):
        validate_explanation(result,record)


def test_generated_summary_never_includes_unchecked_model_prose():
    record,_ = fixture("stroke")
    def mutate(payload,scene,language):
        payload["text"]="Unsupported diagnosis"
    result = generate(record,ExplanationRequest(revision=1,mode="free"),model_for(record,mutate))
    assert "Unsupported diagnosis" not in result.model_dump_json()
    assert all(c.result=="template_fallback" for c in result.checks)


def test_experimental_api_success_separates_envelope_and_payload_modes(tmp_path,monkeypatch):
    import medstory.api as api
    record,_ = fixture("stroke")
    original = api.explain_scenes
    monkeypatch.setattr(api,"explain_scenes",lambda facts,req: original(facts,req,model_for(record)))
    with TestClient(create_app(tmp_path)) as c:
        path = Path("data/integration/MedStory-Sample-Report.pdf")
        upload = c.post("/v1/documents",files={"file":(path.name,path.read_bytes())},
                        data={"source_id":"isolated-test","mode":"baseline_rules","fact_review":True})
        token = upload.json()["data"]["review_id"]
        route = f"/v1/fact-reviews/{token}"
        response = c.post(route+"/decisions",json=dict(revision=0,fact_id="f1",action="verified",source_checked=True))
        assert response.status_code==200
        # Use the single fact actually returned by the isolated gateway.
        observed = c.get("/v1/verified-facts/"+token).json()["data"]
        from medstory.gateway import VerifiedFacts
        record = VerifiedFacts.model_validate(observed)
        result = c.post(route+"/experimental-explanations",json={"revision":1,"mode":"constrained"})
        assert result.status_code==200
        body = result.json()
        assert body["mode"]=="experimental_explanations" and body["data"]["mode"]=="constrained"
        assert len(body["data"]["video_plan"]["scenes"])==3
        assert all(check["result"]=="accepted" for check in body["data"]["checks"])


def test_api_requires_verified_snapshot_and_no_prompt_injection(tmp_path):
    with TestClient(create_app(tmp_path)) as c:
        path = Path("data/integration/MedStory-Sample-Report.pdf")
        upload = c.post("/v1/documents",files={"file":(path.name,path.read_bytes())},
                        data={"source_id":"demo","mode":"baseline_rules","fact_review":True})
        token = upload.json()["data"]["review_id"]
        route = f"/v1/fact-reviews/{token}/experimental-explanations"
        assert c.post(route,json={"revision":0}).status_code==422
        assert c.post(route,json={"revision":1}).status_code==409
        assert c.post(route,json={"revision":0,"prompt":"invent","facts":[]}).status_code==422
        assert c.post(route,json={"revision":0,"mode":"unsafe"}).status_code==422
