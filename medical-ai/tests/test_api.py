import asyncio
import json
from pathlib import Path
import socket
from threading import Thread
import time

import httpx
import pymupdf
import pytest
import uvicorn

from medstory.api import create_app
from medstory.documents import read_document, ocr_ready
from medstory import education


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("MEDSTORY_OLLAMA", raising=False)
    return requests_for(create_app(tmp_path))


def requests_for(app):
    def send(path, **kwargs):
        async def call():
            async with app.router.lifespan_context(app):
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
                    return await http.request("POST" if kwargs else "GET", path, **kwargs)
        response = asyncio.run(call())
        assert response.headers["cache-control"] == "no-store"
        if path != "/openapi.json":
            assert set(response.json()) == {"mode", "notice", "ok", "data", "error"}
        return response
    return send


def test_no_fallback_and_health(client):
    assert not client("/health").json()["data"]["model_ready"]
    assert set(client("/v1/conditions").json()["data"]["conditions"]) == {
        "t2d", "ckd", "myocardial_infarction", "ischemic_stroke", "coronary_artery_disease"}
    assert "/v1/documents" in client("/openapi.json").json()["paths"]
    body = dict(source_id="rep", text="Severe chest pain.")
    resp = client("/v1/symptoms", json=body)
    assert resp.status_code == 503 and resp.json()["data"] is None
    rules = client("/v1/symptoms", json=dict(**body, mode="baseline_rules")).json()
    assert rules["mode"] == "baseline_rules" and rules["data"]["mentions"]
    assert not rules["data"]["condition_mentions"]
    resp = client("/v1/symptoms", json={"text": "PRIVATE INPUT", "mode": "fake"})
    assert resp.status_code == 422 and "PRIVATE INPUT" not in resp.text


def test_documented_schema_matches_live_contract(client):
    assert client("/openapi.json").json() == json.loads(Path("docs/openapi.json").read_bytes())


def test_synthetic_blocked_by_default():
    if not Path("runs/smoke/state.json").exists():
        pytest.skip("Run the synthetic smoke command to exercise this integration")
    client = requests_for(create_app("runs/smoke", "cpu"))
    assert client("/health").json()["data"]["model_status"] == "synthetic_demo"
    body = dict(source_id="rep", text="لا يوجد ألم في الصدر. CKD")
    assert client("/v1/symptoms", json=body).status_code == 503
    result = client("/v1/symptoms", json=dict(**body, mode="synthetic_demo")).json()
    assert result["mode"] == "synthetic_demo" and result["data"]["source_kind"] == "patient"
    assert result["data"]["condition_mentions"][0]["condition_id"] == "ckd"


def test_bad_checkpoint(tmp_path):
    (tmp_path/"state.json").write_text("{}")
    assert requests_for(create_app(tmp_path))("/health").json()["data"]["model_status"] == "load_error"


def test_timeline_and_education(client):
    sources = [dict(source_id="doc", source_kind="document", text="2025-01-01 Possible CKD.",
                    page=2), dict(source_id="me", source_kind="patient", text="Thirst.")]
    events = client("/v1/timeline", json=dict(sources=sources)).json()["data"]["events"]
    assert "uncertainty_in_context" in events[0]["condition_mentions"][0]["flags"]
    assert not events[1]["condition_mentions"]
    assert client("/v1/video-script", json=dict(sources=sources, language="en")).status_code == 422
    body = dict(sources=[dict(**s, confirmed=True) for s in sources], language="en")
    scene, second = client("/v1/video-script", json=body).json()["data"]["scenes"]
    assert "Possible CKD" in scene["narration"] and scene["source"]["page"] == 2
    assert scene["educational_definitions"][0]["scope"] == "general_education"
    assert not second["educational_definitions"]
    assert scene["source"]["quote"] == sources[0]["text"]
    assert client("/v1/explain", json=dict(**body, mode="ollama")).status_code == 503
    body = dict(sources=[dict(source_id="rep", source_kind="document", text="احتشاء دماغي محتمل",
                              confirmed=True, start=12)], language="ar")
    explanation = client("/v1/explain", json=body).json()["data"]["explanations"][0]
    assert explanation["condition_mentions"][0]["start"] == 12
    assert "الدماغ" in explanation["educational_definitions"][0]["general_meaning"]


def test_constrained_ollama(client, monkeypatch):
    monkeypatch.setenv("MEDSTORY_OLLAMA", "1")
    item = dict(index=0, question="meaning", visual="terms", terms=["MRI"])
    def response(url, **kw):
        assert url == "http://127.0.0.1:11434/api/chat" and kw["trust_env"] is False
        assert kw["json"]["format"]["type"] == "object"
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"message": {"content": json.dumps({"items": [item]})}})
    monkeypatch.setattr(education.httpx, "post", response)
    body = dict(mode="ollama", language="en", sources=[
        dict(source_id="s", source_kind="document", confirmed=True, text="MRI. No ischemic stroke.")])
    res = client("/v1/video-script", json=body)
    assert "magnetic resonance imaging" in res.json()["data"]["scenes"][0]["narration"]
    item["terms"] = ["lumbar"]
    assert client("/v1/video-script", json=body).status_code == 503
    item.update(terms=["MRI"], invented_advice="unsafe")
    assert client("/v1/explain", json=body).status_code == 503


def test_pdf_and_report_timeline(client):
    with pymupdf.open() as doc:
        doc.new_page().insert_text((48, 62), "2025-01-03 Possible CKD. eGFR 51")
        doc.new_page().insert_text((48, 62), "2024-05-06 No myocardial infarction.")
        pdf = doc.tobytes()
    upload = {"file": ("demo.pdf", pdf, "application/pdf")}
    response = client("/v1/documents", files=upload, data={"source_id":"doc"})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["pages"][0]["mentions"] is None
    assert data["events"][0]["page"] == 2 and data["events"][1]["page"] == 1
    assert data["pages"][0]["observations"][0]["text"] == "eGFR 51"
    assert data["pages"][0]["condition_mentions"][0]["condition_id"] == "ckd"
    result = client("/v1/documents", files=upload, data={"source_id":"doc", "mode":"baseline_rules"})
    assert result.json()["data"]["pages"][0]["mentions"]
    assert client("/v1/documents", files=upload, data={"source_id":"doc","mode":"trained"}).status_code == 503
    assert client("/v1/documents", files={"file": ("foo.pdf", b"fake")},
                  data={"source_id":"x"}).status_code == 422


@pytest.mark.parametrize("lang,term", [("ar", "ألم في أسفل الظهر"), ("en", "Lower back pain")])
def test_ocr_image_and_scan(client, lang, term):
    assert ocr_ready()
    with pymupdf.open() as doc:
        page = doc.new_page(width=690, height=120)
        direction = "rtl" if lang == "ar" else "ltr"
        page.insert_htmlbox(page.rect, f'<div dir="{direction}" lang="{lang}" style="font-size:46pt">{term}</div>')
        png = page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")
    result = client("/v1/documents", files={"file":("pic.png",png,"image/png")},
                    data={"source_id":"snap","language":lang})
    page = result.json()["data"]["pages"][0]
    assert page["method"] == "ocr" and term in page["text"] and page["needs_review"]
    with pymupdf.open() as doc:
        page = doc.new_page(width=690, height=120)
        page.insert_image(page.rect, stream=png)
        scanned = read_document(doc.tobytes(), lang)
    assert scanned[0]["method"] == "ocr" and term in scanned[0]["text"]


def test_live_uvicorn(tmp_path):
    # Real loopback socket, no paid service and no background process left over.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(create_app(tmp_path), log_level="error", loop="asyncio"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(120):
                if server.started or not thread.is_alive():
                    break
                time.sleep(.05)
            assert server.started
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as http:
                assert http.get("/health").json()["ok"]
                assert http.post("/v1/symptoms", json=dict(mode="baseline_rules", source_id="p",
                                                           text="ألم في الصدر")).json()["data"]["mentions"]
        finally:
            server.should_exit = True
            thread.join(timeout=5)
        assert not thread.is_alive()
