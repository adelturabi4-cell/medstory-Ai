"""Stateless local API. A trained checkpoint must be explicitly available to serve predictions."""
from contextlib import asynccontextmanager
import os
import hashlib
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as HTTPError

from .body_map import locations, from_review
from .platform_view import project
from .documents import MAX_BYTES, OCRUnavailable, ocr_ready, read_document
from .education import EducationRequest, GenerationError, enabled, generate
from .evidence import baseline, condition_mentions
from .conditions import CATALOG, observations
from .clinical import structured
from .completeness import assess, quality
from .gateway import (Gateway, Decision, Review, VerifiedFacts, ScriptRequest, VerifiedScript,
                     SourceReview, AutomatedSourceValidation)
from .storytelling import story
from .planning import PlanningRequest, PlanningError, Understanding, VideoPlan, understand, anchored_plan
from .explanations import ExplanationRequest, ExplanationResult, generate as explain_scenes, guarded_generate
from .schema import Identifier, Strict, Text
from .timeline import Source, TimelineRequest, timeline
from .responses import (Result, Health, Symptoms, CatalogResponse, Report, Timeline,
                        EducationResponse, VideoResponse)

Mode = Literal["trained", "synthetic_demo", "baseline_rules", "experimental"]
NOTICE = "Educational use only. Check the original source and review uncertainty before use."


class SymptomRequest(Strict):
    source_id: Identifier
    text: Text
    mode: Mode = "trained"


def success(envelope_mode, **data):
    notice = "Experimental checkpoint. Unverified extraction for review only." if envelope_mode == "experimental" else NOTICE
    return dict(ok=True, mode=envelope_mode, data=data, error=None, notice=notice)


def failure(status, code, message):
    return JSONResponse(status_code=status, content=dict(ok=False, mode="error", data=None,
                        error=dict(code=code, message=message), notice=NOTICE))


def create_app(run=None, device=None, experimental=None):
    run = Path(run or os.getenv("MEDSTORY_RUN", "runs/production"))
    device = device or os.getenv("MEDSTORY_DEVICE", "auto")
    lock = Lock()
    gateway = Gateway()

    @asynccontextmanager
    async def lifespan(app):
        app.state.extractor = None
        app.state.readiness = "missing"
        if experimental is not None:
            app.state.extractor = experimental()
            app.state.readiness = "experimental"
        elif (run / "state.json").exists():
            try:
                from .engine import Extractor
                loaded = Extractor(run, device)
                app.state.extractor = loaded
                app.state.readiness = "synthetic_demo" if loaded.cfg.synthetic else "trained"
            except Exception:
                # Keep OCR, timeline and rules usable. Never substitute predictions on failure.
                app.state.readiness = "load_error"
        yield
        app.state.extractor = None
        gateway.sessions.clear()

    api = FastAPI(title="MedStory AI", version="2.0.0", lifespan=lifespan,
                  description=NOTICE, responses={422: {"model": Result}, 503: {"model": Result}})

    @api.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        locations = [str(e["loc"][1]) for e in exc.errors() if len(e["loc"]) > 1
                     and e["loc"][1] in {"text", "mode", "file", "sources", "language", "source_id"}]
        fields = ", ".join(sorted(set(locations)))
        return failure(422, "invalid_request", "Check the request schema" + (f" ({fields})" if fields else ""))

    @api.exception_handler(HTTPError)
    async def known_error(request, exc):
        codes = {404: "not_found", 405: "method_not_allowed", 409: "stale_revision", 413: "too_large",
                 422: "invalid_document", 503: "model_unavailable"}
        message = exc.detail if exc.status_code in {409, 413, 422, 503} else "HTTP request failed"
        return failure(exc.status_code, codes.get(exc.status_code, "http_error"), message)

    @api.exception_handler(OCRUnavailable)
    @api.exception_handler(GenerationError)
    async def dependency_error(request, exc):
        return failure(503, "ocr_unavailable" if isinstance(exc, OCRUnavailable)
                       else "generator_unavailable", str(exc))

    @api.exception_handler(Exception)
    async def unexpected(request, exc):
        return failure(500, "processing_error", "Could not process input")

    @api.middleware("http")
    async def privacy(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    def select(mode):
        if mode == "baseline_rules":
            return baseline
        if mode != api.state.readiness or api.state.extractor is None:
            raise HTTPException(503, "Requested checkpoint type is not ready. Check /health.")
        def extract(text):
            with lock:
                return api.state.extractor.extract(text)
        return extract

    @api.get("/health", response_model=Result[Health])
    def health():
        current = api.state.extractor
        return success("status", status="up", model_status=api.state.readiness,
                       model_ready=api.state.readiness == "trained",
                       device=str(current.device) if current else None,
                       epoch=current.meta["epoch"] if current else None,
                       ocr_ready=ocr_ready(), ollama_enabled=enabled(), baseline_available=True)

    @api.post("/v1/symptoms", response_model=Result[Symptoms])
    def symptoms(req: SymptomRequest):
        extract = select(req.mode)
        items = structured(req.text,extract(req.text))
        return success(req.mode, source_id=req.source_id, source_kind="patient",
                       text=req.text, mentions=items["mentions"],
                       condition_mentions=items["condition_mentions"],
                       clinical_observations=items["clinical_observations"])

    @api.post("/v1/symptoms/pain-locations")
    def symptom_locations(req: SymptomRequest):
        """Patient-written text. All returned locations require review."""
        result=symptoms(req)
        return success(req.mode,**locations(result["data"]["clinical_observations"],req.source_id))

    @api.get("/v1/fact-reviews/{review_id}/pain-locations")
    def pain_locations(review_id: str):
        """Return current candidates and a separately verified list."""
        return success("fact_review",**from_review(gateway.review(review_id)))

    @api.get("/v1/fact-reviews/{review_id}/platform")
    def platform_view(review_id: str, revision: int):
        """Project a single revision. A summary requires a complete publication-ready review."""
        review=gateway.review(review_id)
        if review.revision!=revision:
            raise HTTPException(409,"Stale review")
        summary=None
        if review.source_reviewed and all(f.state in ("verified","corrected","rejected") for f in review.candidates) and any(f.state in ("verified","corrected") for f in review.candidates):
            snapshot=gateway.publishable(review_id,revision)
            try:
                summary=understand(snapshot).summary.model_dump()
            except PlanningError as exc:
                raise HTTPException(422,str(exc)) from exc
            gateway.publishable(review_id,revision)
        return success("fact_review",**project(review,summary))

    @api.get("/v1/conditions", response_model=Result[CatalogResponse])
    def conditions():
        return success("reference", conditions=CATALOG, scope="general_education")

    @api.post("/v1/documents", response_model=Result[Report])
    def documents(file: Annotated[UploadFile, File()],
                  source_id: Annotated[str, Form(pattern=r"^[a-zA-Z0-9_.-]{1,96}$")],
                  mode: Annotated[Literal["text_only", "trained", "synthetic_demo", "baseline_rules", "experimental"],
                                  Form()] = "text_only",
                  language: Annotated[Literal["en", "ar", "mixed"], Form()] = "mixed",
                  force_ocr: Annotated[bool, Form()] = False,
                  fact_review: Annotated[bool, Form()] = False):
        extract = None if mode == "text_only" else select(mode)
        content = file.file.read(MAX_BYTES+1)
        if len(content) > MAX_BYTES:
            raise HTTPException(413, "File exceeds 10 MiB")
        try:
            pages = read_document(content, language, force_ocr)
        except ValueError as exc:
            raise HTTPException(422, "Invalid document. Check file type, encryption and size limits.") from exc
        sources = []
        for page in pages:
            text = page["text"]
            page.update(structured(text,extract(text) if extract else None,
                                   page["page"],page["method"],page["layout"]))
            assess(page)
            if page["method"]=="ocr":
                warnings = page["ocr_evidence"]["warnings"]
                for lab in page["laboratory"]:
                    lab["issues"] = sorted(set(lab["issues"]+warnings))
            if not extract:
                page["mentions"] = None
                page["clinical_observations"] = []
            page["observations"] = observations(page["text"])
            if page["text"].strip():
                sources.append(Source(source_id=source_id, source_kind="document",
                                      text=page["text"], page=page["page"]))
        report = dict(source_id=source_id, source_kind="document",pages=pages,events=timeline(sources))
        if fact_review:
            if not extract:
                raise HTTPException(422,"Fact reviews require an extraction mode")
            report["review_id"] = gateway.start(report,hashlib.sha256(content).hexdigest(),mode)
        return success(mode, **report)

    @api.get("/v1/fact-reviews/{review_id}",response_model=Result[Review])
    def review(review_id: str):
        """Return the original extraction, including OCR evidence, and all decisions."""
        return success("fact_review",**gateway.review(review_id).model_dump())

    @api.post("/v1/fact-reviews/{review_id}/decisions",response_model=Result[Review],
              responses={409:{"model":Result}})
    def decide(review_id: str, decision: Decision):
        """Apply one explicit decision to one fact at the supplied revision."""
        return success("fact_review",**gateway.review(review_id,decision).model_dump())

    def reprocess_source(original,transcriptions,mode):
        extract=select(mode)
        pages=[]
        sources=[]
        for item in transcriptions:
            text=item.text
            page=dict(text=text,page=item.page,method="transcription",layout=[],ocr_confidence=None,
                      needs_review=True,observations=observations(text),quality=quality(text))
            page.update(structured(text,extract(text),item.page,"transcription"))
            assess(page)
            pages.append(page)
            sources.append(Source(source_id=original["source_id"],source_kind="document",page=item.page,text=text))
        return dict(source_id=original["source_id"],source_kind="document",pages=pages,events=timeline(sources))

    @api.post("/v1/symptom-reviews",response_model=Result[Review])
    def symptom_review(req: SymptomRequest):
        """Review a written patient statement as its own one-page transcription."""
        if len(req.text)>5000:
            raise HTTPException(422,"Written symptoms exceed 5,000 characters")
        page=Source(source_id=req.source_id,source_kind="patient",page=1,text=req.text)
        report=reprocess_source({"source_id":req.source_id},[page],req.mode)
        token=gateway.start(report,hashlib.sha256(req.text.encode("utf8")).hexdigest(),req.mode,submitted_text=True)
        return success("fact_review",**gateway.review(token).model_dump())

    @api.post("/v1/fact-reviews/{review_id}/source-review",response_model=Result[Review],
              responses={409:{"model":Result}})
    def review_source(review_id:str,req:SourceReview):
        """Attest that every page was checked against the original. Edits reset fact decisions."""
        return success("fact_review",**gateway.source_review(review_id,req,reprocess_source).model_dump())

    @api.post("/v1/fact-reviews/{review_id}/automatic-source-validation",response_model=Result[Review],
              responses={409:{"model":Result}})
    def automatic_source_validation(review_id:str,req:AutomatedSourceValidation):
        """Validate clean native PDF text or an unchanged written statement."""
        return success("fact_review",**gateway.automated_source_validation(review_id,req).model_dump())

    @api.post("/v1/fact-reviews/{review_id}/automatic-review",response_model=Result[Review])
    def automatic_review(review_id:str,req:AutomatedSourceValidation):
        return success("fact_review",**gateway.automatic_review(review_id,req).model_dump())

    @api.post("/v1/fact-reviews/{review_id}/publication",response_model=Result[VideoPlan],
              responses={409:{"model":Result}})
    def publication(review_id:str,req:PlanningRequest):
        """Return the deterministic export only after source and individual fact review."""
        if req.strategy!="template":
            raise HTTPException(422,"Publication requires deterministic storytelling")
        snapshot=gateway.publishable(review_id,req.revision)
        try:
            output=story(snapshot,req)
        except PlanningError as exc:
            raise HTTPException(422,str(exc)) from exc
        gateway.publishable(review_id,req.revision)
        return success("reviewed_video_plan",**output.model_dump())

    @api.get("/v1/verified-facts/{review_id}",response_model=Result[VerifiedFacts])
    def facts(review_id: str):
        """Return accepted patient facts only. Unreviewed evidence stays in the review."""
        return success("verified_facts",**gateway.verified(review_id).model_dump())

    @api.post("/v1/fact-reviews/{review_id}/video-script",response_model=Result[VerifiedScript],
              responses={409:{"model":Result}})
    def verified_script(review_id: str, req: ScriptRequest):
        """Use only accepted current facts at this revision for patient-specific narration."""
        return success("verified_template",**gateway.script(review_id,req).model_dump())

    def draft(review_id,mode,output):
        response=success(mode,**output.model_dump())
        if gateway.incomplete(review_id):
            response["notice"]="INCOMPLETE EXTRACTION POSSIBLE. Draft only. Compare every page to the original and correct the transcription before publication."
        return response

    def current_facts(review_id,revision):
        snapshot = gateway.verified(review_id)
        if snapshot.revision!=revision:
            raise HTTPException(409,"Stale review. Refresh the accepted facts.")
        return snapshot

    @api.post("/v1/fact-reviews/{review_id}/understanding",response_model=Result[Understanding],
              responses={409:{"model":Result}})
    def understanding(review_id:str,req:PlanningRequest):
        """Bilingual summary and evidence cards for a current, accepted fact snapshot."""
        snapshot = current_facts(review_id,req.revision)
        try:
            output = understand(snapshot)
        except PlanningError as exc:
            raise HTTPException(422,str(exc)) from exc
        current_facts(review_id,req.revision)
        return success("medical_understanding",**output.model_dump())

    @api.post("/v1/fact-reviews/{review_id}/video-plan",response_model=Result[VideoPlan],
              responses={409:{"model":Result}})
    def video_plan(review_id:str,req:PlanningRequest):
        """Create a bilingual scene plan. No client-supplied facts or free-text prompts."""
        snapshot = current_facts(review_id,req.revision)
        try:
            output = anchored_plan(snapshot,req)
        except PlanningError as exc:
            raise HTTPException(422,str(exc)) from exc
        current_facts(review_id,req.revision)
        return draft(review_id,"video_plan",output)

    @api.post("/v1/fact-reviews/{review_id}/story", response_model=Result[VideoPlan],
              responses={409:{"model":Result}})
    def medical_story(review_id:str, req:PlanningRequest):
        """Create a deterministic bilingual story using the existing 3D video-plan contract."""
        snapshot = current_facts(review_id,req.revision)
        if req.strategy != "template":
            raise HTTPException(422,"Use experimental-explanations for Qwen Constrained.")
        try:
            output = story(snapshot,req)
        except PlanningError as exc:
            raise HTTPException(422,str(exc)) from exc
        current_facts(review_id,req.revision)
        return draft(review_id,"video_plan",output)

    @api.post("/v1/fact-reviews/{review_id}/experimental-explanations",
              response_model=Result[ExplanationResult],responses={409:{"model":Result}})
    def experimental_explanations(review_id:str,req:ExplanationRequest):
        """Opt-in bilingual drafting. Return only validated narration and fallback reasons."""
        snapshot = current_facts(review_id,req.revision)
        try:
            output = guarded_generate(snapshot,req,explain_scenes)
        except PlanningError as exc:
            raise HTTPException(422,str(exc)) from exc
        current_facts(review_id,req.revision)
        return draft(review_id,"experimental_explanations",output)

    @api.post("/v1/transcription", response_model=Result[Report])
    def transcription(req: TimelineRequest):
        """Recompute offsets for edited pages. Original PDF boxes no longer apply."""
        pages = []
        for src in req.sources:
            if src.page is None or src.source_kind!="document" or src.source_id!=req.sources[0].source_id:
                raise HTTPException(422, "One document with numbered pages required")
            text = src.text
            page = dict(text=text,page=src.page,method="transcription",layout=[],ocr_confidence=None,
                        needs_review=True,observations=observations(text))
            page.update(structured(text,select("experimental")(text),src.page,"transcription"))
            pages.append(page)
        return success("experimental",source_id=req.sources[0].source_id,source_kind="document",
                       pages=pages,events=timeline(req.sources))

    @api.post("/v1/timeline", response_model=Result[Timeline])
    def organize(req: TimelineRequest):
        return success("source_ordering", events=timeline(req.sources))

    @api.post("/v1/explain", response_model=Result[EducationResponse])
    def explain(req: EducationRequest):
        return success(req.mode, **generate(req, False))

    @api.post("/v1/video-script", response_model=Result[VideoResponse])
    def script(req: EducationRequest):
        """General educational examples. Patient-specific scripts require an accepted review."""
        return success(req.mode, scope="general_education", **generate(req, True))

    return api


app = create_app()
