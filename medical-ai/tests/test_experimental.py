import hashlib
import json
from pathlib import Path
import pytest
from medstory.experimental import ExperimentalExtractor, SETTINGS, app
from medstory.api import create_app
from test_api import requests_for


def test_experimental_checkpoint_rejects_bad_hash():
    with pytest.raises(ValueError,match="checksum"):
        ExperimentalExtractor(dict(SETTINGS,sha256="0"*64))


def test_production_rejects_experimental(tmp_path):
    send = requests_for(create_app(tmp_path))
    response = send("/v1/symptoms",json={"source_id":"demo","text":"Pain","mode":"experimental"})
    assert response.status_code==503 and response.json()["data"] is None


def test_fixture_integrity():
    root = Path("data/integration")
    refs = json.loads((root/"reference.json").read_bytes())
    assert len(refs)==20
    for item in refs:
        row = item["record"]
        pdf = root/"reports"/(row["id"]+".pdf")
        assert hashlib.sha256(pdf.read_bytes()).hexdigest()==item["pdf_sha256"]
        for s in row["spans"]+item["observations"]:
            assert row["text"][s["start"]:s["end"]]==s["text"]


def test_experimental_results():
    root = Path("data/integration")
    data = json.loads((root/"integration.json").read_bytes())
    assert data["health"]["data"]["model_status"]=="experimental"
    assert not data["health"]["data"]["model_ready"]
    assert len(data["cases"])==20
    for case in data["cases"]:
        result = json.loads((root/"results"/(case["id"]+".json")).read_bytes())
        assert result["document"]["mode"]=="experimental"
        assert result["script"]["data"]["review_required"]
        for p in result["document"]["data"]["pages"]:
            for m in p["mentions"]:
                assert "review_required" in m["flags"]
                assert m["status"]=="unverified_mention"
            if case["lab_only"]:
                assert not p["condition_mentions"]
