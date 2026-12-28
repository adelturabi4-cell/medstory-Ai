"""Fictional sources exercising the same revision and publication gates as the platform."""
import pytest
from fastapi.testclient import TestClient

from medstory.api import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as session:
        yield session


def run(client, text):
    review = client.post("/v1/symptom-reviews", json={
        "mode": "baseline_rules", "text": text, "source_id": "fictional"
    }).json()["data"]
    path = "/v1/fact-reviews/" + review["review_id"]
    assert client.post(path + "/automatic-review", json={"revision": 0}).status_code == 409
    checked = client.post(path + "/automatic-source-validation", json={"revision": 0}).json()["data"]
    assert checked["source_history"][0]["validation_method"] == "submitted_text_integrity"
    result = client.post(path + "/automatic-review", json={"revision": checked["revision"]}).json()["data"]
    assert client.post(path + "/automatic-review", json={"revision": checked["revision"]}).status_code == 409
    view = client.get(path + "/platform", params={"revision": result["revision"]}).json()["data"]
    return path, view


@pytest.mark.parametrize("text,sites", [
    ("Pain in the left knee and right shoulder.", ["left_knee", "right_shoulder"]),
    ("ألم في الركبة اليسرى. ألم في الكتف الأيمن.", ["left_knee", "right_shoulder"]),
    ("Pain in both feet.", ["left_foot", "right_foot"]),
    ("Confirmed coronary artery disease. Pain.", []),
])
def test_automatic_publication(client, text, sites):
    path, view = run(client, text)
    assert view["pain"]["verifiedPainLocations"] == sites
    assert view["summary"] and view["automatic_review"]["accepted"]
    assert not view["automatic_review"]["left_for_review"]
    for fact in view["evidence"].values():
        source = fact["source"]
        assert text[source["start"]:source["end"]] == fact["original_quote"]
    assert client.post(path + "/publication", json={"revision": view["revision"]}).status_code == 200


def test_conflict_and_uncertainty(client):
    path, view = run(client, "Pain in left knee. No pain. Possible ischemic stroke. Fatigue.\n"
                             "Glucose 90 mg/dL\nGlucose 110 mg/dL")
    assert view["pain"]["verifiedPainLocations"] == []
    assert {"conflicting_information", "uncertain"} <= set(view["exclusions"].values())
    plan = client.post(path + "/publication", json={"revision": view["revision"]}).json()["data"]
    assert len(plan["scenes"]) == 1
    assert plan["scenes"][0]["patient_fact_ids"] == [f["id"] for f in view["facts"] if f["value"] == "Fatigue"]


def test_no_verified_findings(client):
    path, view = run(client, "No pain. Possible ischemic stroke.")
    assert view["summary"] is None
    assert client.post(path + "/publication", json={"revision": view["revision"]}).status_code == 422
