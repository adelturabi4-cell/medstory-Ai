import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from medstory.api import create_app
from medstory.planning import PlanningError, PlanningRequest, VerifiedFacts, VideoPlan, plan
from medstory.storytelling import story
from scripts.planning.fixtures import fixture
from scripts.planning.story_demo import SOURCE


@pytest.fixture
def demo():
    return VerifiedFacts.model_validate(json.loads(SOURCE.read_text("utf8"))["verified_facts"])


def build(snapshot):
    return story(snapshot, PlanningRequest(revision=snapshot.revision))


@pytest.mark.parametrize("name",["english","arabic","stroke","lab_only"])
def test_bilingual_coverage(name):
    snapshot,_ = fixture(name)
    output = build(snapshot)
    assert output == build(snapshot)
    assert VideoPlan.model_validate(output.model_dump()) == output
    assert output.strategy == "template"
    assert output.review_status == "requires_review"
    facts = {f.fact_id:f for f in snapshot.facts}
    assert {k for row in output.scenes for k in row.patient_fact_ids} == facts.keys()
    for row in output.scenes:
        assert row.source_references == [facts[k].source for k in row.patient_fact_ids]
        assert row.narration_en and row.narration_ar
        if row.scene_type=="history":
            assert not row.anatomical_targets and not row.medical_evidence_ids
    assert {k for row in output.scenes for k in row.medical_evidence_ids} == {e.id for e in output.evidence}
    if name=="lab_only":
        assert all(row.scene_type=="laboratory" for row in output.scenes)
    if name=="arabic":
        assert "٤٫٤" in output.scenes[-1].narration_ar
        assert "٣٫٥–٥٫١" in output.scenes[-1].on_screen_text.ar


def test_story_preserves_archived_plan_and_nested_sources(demo):
    original = json.loads(SOURCE.read_text("utf8"))
    request = PlanningRequest(revision=demo.revision)
    output = build(demo)
    assert plan(demo,request) == VideoPlan.model_validate(original["template_plan"])
    assert output == VideoPlan.model_validate(json.loads(
        Path("docs/audit/story/DEMO-EN-021.json").read_text("utf8"))["after"])
    assert len(output.scenes) < len(original["template_plan"]["scenes"])
    assert 90 <= sum(row.duration_seconds for row in output.scenes) <= 150
    first = output.scenes[0]
    assert first.on_screen_text.en == "2025-11-18"
    assert "November 18, 2025" in first.narration_en
    assert "نوفمبر" in first.narration_ar
    symptom = next(row for row in output.scenes if row.scene_type=="symptom")
    assert {"f7","f11","f13"} <= set(symptom.patient_fact_ids)
    assert "3 out of 10" in symptom.narration_en and "3 من 10" in symptom.narration_ar
    assert "soles of both feet" in symptom.narration_en
    assert "Location —" not in symptom.narration_en
    negated = next(row for row in output.scenes if row.scene_type=="negation")
    assert "no chest pain or shortness of breath" in negated.narration_en
    assert "عدم وجود" in negated.narration_ar
    assert output.scenes[-1].scene_type=="follow_up"


def test_speech_is_separate_from_measurements(demo):
    output = build(demo)
    labs = [row for row in output.scenes if row.scene_type=="laboratory"]
    assert [row.comparison for row in labs]==["above","above","above","unavailable","within"]
    for row in labs:
        lab = next(f.measurement for f in demo.facts if f.fact_id in row.patient_fact_ids)
        for screen,spoken in [(row.on_screen_text.en,row.narration_en),(row.on_screen_text.ar,row.narration_ar)]:
            assert lab.value+" "+lab.unit in screen
            assert lab.value in spoken
            assert lab.unit not in spoken
            if lab.reference_interval:
                assert "–".join(lab.reference_interval) in screen
                assert all(x in spoken for x in lab.reference_interval)
    assert "H B A one C" in labs[0].narration_en
    assert "E G F R" in labs[3].narration_en
    assert "no reference range" in labs[3].narration_en
    assert "لم يذكر" in labs[3].narration_ar


def test_qualified_result_has_no_inferred_comparison():
    snapshot,_ = fixture("lab_only")
    snapshot.facts[-1].measurement.qualifier = "<"
    row = build(snapshot).scenes[-1]
    assert row.comparison=="unavailable"
    assert "<4.7 mmol/L" in row.on_screen_text.en
    assert "less than 4.7" in row.narration_en
    assert "أقل من 4.7" in row.narration_ar


def test_story_rejects_stale_unresolved_and_unlinked(demo):
    with pytest.raises(PlanningError):
        story(demo,PlanningRequest(revision=demo.revision+1))
    demo.facts[0].assertion = "uncertain"
    with pytest.raises(PlanningError):
        build(demo)
    demo.facts[0].assertion = "documented"
    demo.facts[3].symptom_id = "f1"
    with pytest.raises(PlanningError):
        build(demo)


def test_story_endpoint_uses_server_snapshot(tmp_path,monkeypatch,demo):
    from medstory import gateway
    with TestClient(create_app(tmp_path)) as client:
        monkeypatch.setattr(gateway.Gateway,"verified",lambda self,review_id:demo)
        url = "/v1/fact-reviews/"+demo.review_id+"/story"
        body = {"revision":demo.revision}
        response = client.post(url,json=body)
        assert response.status_code==200
        assert VideoPlan.model_validate(response.json()["data"]) == build(demo)
        assert client.post(url,json={"revision":demo.revision+1}).status_code==409
        assert client.post(url,json={**body,"facts":[]}).status_code==422
        assert client.post(url,json={**body,"strategy":"local"}).status_code==422
