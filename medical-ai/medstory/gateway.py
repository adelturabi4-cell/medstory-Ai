"""Short-lived, server-owned fact reviews for the local MedStory service."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
import hashlib
import secrets
from threading import Lock
from time import monotonic
from typing import Literal

from fastapi import HTTPException
from pydantic import Field, model_validator

from .laboratory import NUMBER, UNIT, canonical, decimal
from .responses import Report
from .followup import instruction
from .timeline import ISO
from .schema import Identifier, Label, Strict

State = Literal["extracted", "requires_review", "verified", "corrected", "rejected"]
Assertion = Literal["documented", "negated", "uncertain", "historical", "family_history", "unknown"]
LabField = Literal["name","value","qualifier","unit","reference_interval","reference_unit","flag"]
LAB_FIELDS = {"name","value","qualifier","unit","reference_interval","reference_unit","flag"}
ACCEPTED = {"verified","corrected"}
ASSOCIATIONS = ("location","duration","severity","pain_score","spread")
TTL_SECONDS = 1800


class SourceRef(Strict):
    source_id: Identifier
    page: int
    start: int
    end: int
    method: Literal["pdf_text","ocr","transcription"]
    document_sha256: str


class Measurement(Strict):
    name: str
    value: str | None
    unit: str | None
    reference_interval: list[str] | None
    reference_unit: str | None
    qualifier: str | None
    flag: str | None


class LabCorrection(Strict):
    value: str = Field(min_length=1,max_length=32)
    unit: str = Field(min_length=1,max_length=64)
    reference_interval: list[str] | None = Field(min_length=2,max_length=2)
    reference_unit: str | None = Field(default=None,max_length=64)
    qualifier: Literal["<",">","≤","≥"] | None = None
    flag: Literal["H","L","High","Low","high","low","abnormal","مرتفع","منخفض","غير طبيعي","↑","↓"] | None = None


class Decision(Strict):
    revision: int = Field(ge=0)
    fact_id: str = Field(pattern=r"^f[1-9][0-9]*$")
    action: Literal["verified","corrected","rejected"]
    source_checked: bool
    decimal_checked: bool = False
    checked_fields: list[LabField] = Field(default_factory=list,max_length=7)
    correction: LabCorrection | None = None

    @model_validator(mode="after")
    def explicit(self):
        if not self.source_checked or len(set(self.checked_fields))!=len(self.checked_fields):
            raise ValueError("Explicit review of this source is required")
        if (self.action=="corrected") != (self.correction is not None):
            raise ValueError("A correction is required only for corrected decisions")
        return self


class Fact(Strict):
    fact_id: str
    state: State
    label: Label | Literal["laboratory","event_date","follow_up"]
    text: str | None
    assertion: Assertion | None
    condition_id: str | None
    measurement: Measurement | None
    symptom_id: str | None
    source: SourceRef


class VerifiedFact(Fact):
    state: Literal["verified","corrected"]


class Candidate(Fact):
    issues: list[str]
    blocked: list[str]
    original_quote: str


class AuditEntry(Strict):
    revision: int
    timestamp: str
    decision: Decision
    before: Fact
    after: Fact


class ReviewedPage(Strict):
    page: int = Field(ge=1,le=20)
    text: str = Field(min_length=1,max_length=30000)


class SourceReview(Strict):
    revision: int = Field(ge=0)
    source_checked: Literal[True]
    complete: Literal[True]
    pages: list[ReviewedPage] = Field(min_length=1,max_length=20)


class AutomatedSourceValidation(Strict):
    revision: int = Field(ge=0)


class SourceAudit(Strict):
    revision: int
    before: Report
    decisions: list[AuditEntry]
    pages: list[ReviewedPage]
    validation_method: Literal["manual_visual", "automated_pdf_text_integrity", "submitted_text_integrity"] = "manual_visual"


class Review(Strict):
    schema_version: Literal["1.0"] = "1.0"
    review_id: str
    revision: int
    report: Report
    candidates: list[Candidate]
    history: list[AuditEntry]
    automatic: dict[str, str | None] = Field(default_factory=dict)
    source_reviewed: bool = False
    source_history: list[SourceAudit] = Field(default_factory=list)


class VerifiedFacts(Strict):
    schema_version: Literal["1.0"] = "1.0"
    review_id: str
    revision: int
    facts: list[VerifiedFact]


class ScriptRequest(Strict):
    revision: int = Field(ge=0)
    language: Literal["en","ar"]


class VerifiedScene(Strict):
    scene: int
    narration: str
    fact_ids: list[str]
    sources: list[SourceRef]


class VerifiedScript(Strict):
    review_id: str
    revision: int
    language: Literal["en","ar"]
    scenes: list[VerifiedScene]
    scope: Literal["verified_patient_facts"] = "verified_patient_facts"
    review_required: Literal[True] = True


def invalid(message):
    raise HTTPException(422,message)


def validate_measurement(lab):
    if not lab.value or not re.fullmatch(NUMBER,lab.value):
        invalid("Check the exact numeric value")
    if not lab.unit or not UNIT.fullmatch(lab.unit):
        invalid("A recognized unit is required")
    if lab.reference_unit and (not lab.reference_interval or
            canonical(lab.reference_unit)!=canonical(lab.unit)):
        invalid("The reference unit must match the measurement")
    if lab.reference_interval is not None:
        bounds = lab.reference_interval
        if len(bounds)!=2 or not all(re.fullmatch(NUMBER,x) for x in bounds):
            invalid("Check both reference limits")
        low,high = map(decimal,bounds)
        if low>high:
            invalid("Reference limits are reversed")
        if lab.flag and not lab.qualifier:
            value = decimal(lab.value)
            if (lab.flag.casefold() in ("l","low","منخفض","↓") and value>=low or
                    lab.flag.casefold() in ("h","high","مرتفع","↑") and value<=high):
                invalid("Flag conflicts with the reference interval")


def candidates_for(report,checksum):
    facts = {}
    for page in report["pages"]:
        anchors = {}
        for entity in [*(page["mentions"] or []),*page["laboratory"]]:
            label = entity.get("label","laboratory")
            fact_id = "f"+str(len(facts)+1)
            source = SourceRef(source_id=report["source_id"],page=page["page"],
                               start=entity["start"],end=entity["end"],method=page["method"],
                               document_sha256=checksum)
            quote = page["text"][source.start:source.end]
            if quote!=entity["text"]:
                invalid("Source offsets do not match the report")
            lab = None
            issues = list(entity.get("issues",[]))
            blocked = []
            assertion = entity.get("assertion")
            if label=="laboratory":
                lab = Measurement(**{k:entity[k] for k in LAB_FIELDS})
            else:
                anchors[label,source.start,source.end] = fact_id
                if assertion not in ("documented","historical","negated"):
                    blocked.append("unresolved_or_nonpatient_assertion")
                if "ambiguous_abbreviation" in entity["flags"]:
                    blocked.append("ambiguous_condition")
                if page["method"]=="ocr":
                    issues.append("ocr_check")
            facts[fact_id] = Candidate(fact_id=fact_id,label=label,source=source,original_quote=quote,
                text=quote if lab is None else None,measurement=lab,condition_id=entity.get("condition_id"),
                assertion=assertion,symptom_id=None,issues=issues,blocked=blocked,
                state="requires_review" if issues or blocked else "extracted")
        # Dates and follow-up are separate decisions, never inferred from an accepted diagnosis.
        for event in report["events"]:
            if event["page"]!=page["page"]:
                continue
            line = event["text"]
            if event["event_date"] and event["date_basis"]=="text_date_unconfirmed":
                date_match = ISO.search(line)
                if not date_match:
                    continue
                label = "event_date"
                start,end = event["start"]+date_match.start(),event["start"]+date_match.end()
            elif instruction(line):
                label = "follow_up"
                start,end = event["start"],event["end"]
            else:
                continue
            fact_id = "f"+str(len(facts)+1)
            ref = SourceRef(source_id=report["source_id"],page=page["page"],start=start,end=end,
                            method=page["method"],document_sha256=checksum)
            quote = page["text"][start:end]
            facts[fact_id] = Candidate(fact_id=fact_id,label=label,source=ref,original_quote=quote,
                text=quote,measurement=None,condition_id=None,assertion=None,symptom_id=None,
                issues=["ocr_check"] if page["method"]=="ocr" else [],blocked=[],state="requires_review")
        # An association needs both an explicit relation and a separately accepted symptom.
        parents = defaultdict(set)
        def anchor(item):
            return anchors[item["label"],item["start"],item["end"]]
        for observation in page["clinical_observations"]:
            if observation["review_required"] or observation["assertion"]!="documented":
                continue
            parent = anchor(observation["symptom"])
            associations = [(role,observation[role]) for role in ASSOCIATIONS]
            associations.extend(("location",item) for item in observation.get("additional_locations",[]))
            for role,item in associations:
                if item and item["assertion"]=="documented":
                    parents[anchor(item)].add(parent)
                    if role=="location":
                        for key,child in anchors.items():
                            label,start,end = key
                            if label=="body_region" and item["start"]<=start and end<=item["end"]:
                                parents[child].add(parent)
        for child in anchors.values():
            fact = facts[child]
            if fact.label in ("condition","symptom_type"):
                continue
            if len(parents[child])==1 and fact.assertion=="documented":
                fact.symptom_id = next(iter(parents[child]))
            else:
                fact.state = "requires_review"
                fact.blocked.append("unsupported_association")
    return facts


def accepted(fact):
    return Fact.model_validate(fact.model_dump(exclude={"original_quote","blocked","issues"}))


@dataclass
class Session:
    report: dict
    facts: dict
    revision: int = 0
    history: list = field(default_factory=list)
    touched: float = field(default_factory=monotonic)
    checksum: str = ""
    mode: str = "experimental"
    source_history: list = field(default_factory=list)
    submitted_text: bool = False
    automatic: dict = field(default_factory=dict)

    def decide(self,decision):
        if decision.revision!=self.revision:
            raise HTTPException(409,"Stale review. Reload before making another decision.")
        fact = self.facts.get(decision.fact_id)
        if fact is None:
            invalid("Unknown fact for this review")
        if len(self.history)>=2000:
            invalid("Review history limit reached")
        if fact.state=="rejected":
            invalid("Rejected facts are final in this review")
        if decision.action=="verified" and fact.state in ACCEPTED:
            invalid("This fact was already accepted")
        updated = fact.model_copy(deep=True)
        if decision.action!="rejected":
            if fact.blocked:
                invalid("Unresolved facts cannot be accepted")
            if fact.symptom_id and self.facts[fact.symptom_id].state not in ACCEPTED:
                invalid("Review the linked symptom first")
            if fact.measurement:
                if set(decision.checked_fields)!=LAB_FIELDS:
                    invalid("Check every lab field against the source, including missing fields")
                if "possible_missing_decimal" in fact.issues and not decision.correction and not decision.decimal_checked:
                    invalid("Confirm decimal placement against the original or correct the reading")
                if decision.correction:
                    lab = Measurement(name=fact.measurement.name,**decision.correction.model_dump())
                    if lab==fact.measurement:
                        invalid("No fields changed")
                    updated.measurement = lab
                elif set(fact.issues)-{"ocr_check","numeric_disagreement","low_word_confidence",
                        "confidence_unavailable","unmapped_words","unread_ink_bands","unit_before_value",
                        "possible_missing_decimal",
                        "missing_unit","unparsed_measurement","ambiguous_alphanumeric_token","qualified_value"}:
                    invalid("Ambiguous lab evidence must be corrected or rejected")
                validate_measurement(updated.measurement)
            elif decision.correction or decision.checked_fields:
                invalid("Only laboratory facts accept lab fields")
        elif decision.checked_fields:
            invalid("Rejection does not approve any fields")
        updated.state = decision.action
        self.revision += 1
        self.history.append(AuditEntry(revision=self.revision,timestamp=datetime.now(timezone.utc).isoformat(),
                                       decision=decision,before=accepted(fact),after=accepted(updated)))
        self.facts[fact.fact_id] = updated

    def verified(self,review_id):
        facts = [VerifiedFact.model_validate(accepted(f).model_dump()) for f in self.facts.values() if f.state in ACCEPTED and
                 (not f.symptom_id or self.facts[f.symptom_id].state in ACCEPTED)]
        return VerifiedFacts(review_id=review_id,revision=self.revision,facts=facts)


class Gateway:
    """In-memory capability IDs, bounded retention and atomic revision checks."""
    def __init__(self):
        self.sessions = {}
        self.lock = Lock()

    def prune(self):
        cutoff = monotonic()-TTL_SECONDS
        for token in list(self.sessions):
            if self.sessions[token].touched<cutoff:
                del self.sessions[token]

    def start(self,report,checksum,mode="experimental",*,submitted_text=False):
        token = secrets.token_hex(24)
        session = Session(report,candidates_for(report,checksum),checksum=checksum,mode=mode,submitted_text=submitted_text)
        with self.lock:
            self.prune()
            if len(self.sessions)>=32:
                raise HTTPException(503,"Review capacity reached")
            self.sessions[token] = session
        return token

    def get(self,token):
        self.prune()
        session = self.sessions.get(token)
        if session is None:
            raise HTTPException(404,"Review unavailable")
        session.touched = monotonic()
        return session

    def review(self,token,decision=None):
        with self.lock:
            session = self.get(token)
            if decision:
                session.decide(decision)
                session.automatic.pop(decision.fact_id, None)
            return Review(review_id=token,revision=session.revision,report=session.report,
                          candidates=list(session.facts.values()),history=list(session.history),
                          automatic=session.automatic.copy(),source_reviewed=bool(session.source_history),source_history=session.source_history)

    def source_review(self,token,request,reprocess,validation_method="manual_visual"):
        """Source review never accepts a fact. A new transcription invalidates old decisions."""
        with self.lock:
            session = self.get(token)
            if request.revision!=session.revision:
                raise HTTPException(409,"Stale source review")
            if len(session.source_history)>=5:
                invalid("Source review limit reached")
            original=session.report["pages"]
            if [x.page for x in request.pages]!=[p["page"] for p in original]:
                invalid("Review every page in order")
            if any(not x.text.strip() for x in request.pages) or sum(len(x.text) for x in request.pages)>100000:
                invalid("Supply a complete transcription")
            from .completeness import text_warnings
            if any(text_warnings(x.text) for x in request.pages):
                invalid("Correct unreadable text before completing source review")
            changed=any(x.text!=p["text"] for x,p in zip(request.pages,original,strict=True))
            for x,p in zip(request.pages,original,strict=True):
                issues=p.get("quality",{}).get("warnings",[])
                if x.text==p["text"] and any(k in issues for k in ("recovery_inconclusive","recovery_unavailable",
                        "empty_ocr","unread_ink_bands","possible_missing_lines","possible_missing_narrative")):
                    invalid("Correct the incomplete page transcription first")
            updated=session.report
            facts=session.facts
            if changed:
                updated=reprocess(session.report,request.pages,session.mode)
                facts=candidates_for(updated,session.checksum)
            session.source_history.append(SourceAudit(revision=session.revision,before=session.report,
                decisions=list(session.history),pages=request.pages,validation_method=validation_method))
            session.report=updated
            session.facts=facts
            if changed:
                session.history=[]
                session.automatic.clear()
            session.revision+=1
        return self.review(token)

    def automated_source_validation(self,token,request):
        """Check native PDF integrity or the exact text submitted as a written statement."""
        with self.lock:
            session=self.get(token)
            if request.revision!=session.revision:
                raise HTTPException(409,"Stale source validation")
            pages=session.report["pages"]
            if session.source_history:
                invalid("Source already reviewed")
            written = session.submitted_text and len(pages)==1 and pages[0]["method"]=="transcription"
            if written:
                if hashlib.sha256(pages[0]["text"].encode("utf8")).hexdigest()!=session.checksum:
                    invalid("Written source mismatch")
            elif not pages or any(page.get("method")!="pdf_text" for page in pages):
                invalid("Automatic source validation requires native PDF text on every page")
            if any(not page.get("text","").strip()
                   or page.get("quality",{}).get("warnings")
                   or page.get("quality",{}).get("requires_source_review")
                   for page in pages):
                invalid("The extracted text is not complete enough for automatic source validation")
            # Candidate offsets and quotes are checked against this immutable extraction
            # when the fact review is created. This checks integrity, not clinical accuracy.
            request_pages=[ReviewedPage(page=page["page"],text=page["text"]) for page in pages]
        review_request=SourceReview(
            revision=request.revision,source_checked=True,complete=True,pages=request_pages
        )
        method = "submitted_text_integrity" if written else "automated_pdf_text_integrity"
        return self.source_review(token,review_request,lambda *_:None,method)

    def automatic_review(self,token,request):
        from .automatic import decide_all
        with self.lock:
            session = self.get(token)
            if request.revision != session.revision:
                raise HTTPException(409,"Stale review")
            if not session.source_history:
                raise HTTPException(409,"Check the source first")
            decide_all(session)
        return self.review(token)

    def incomplete(self,token):
        with self.lock:
            session=self.sessions.get(token)
            return bool(session and not session.source_history and any(
                p.get("quality",{}).get("requires_source_review") for p in session.report["pages"]))

    def publishable(self,token,revision):
        with self.lock:
            session=self.get(token)
            if revision!=session.revision:
                raise HTTPException(409,"Stale review")
            if not session.source_history:
                invalid("Review the complete source before publication")
            if any(f.state not in ACCEPTED|{"rejected"} for f in session.facts.values()):
                invalid("Resolve every candidate before publication")
            snapshot=session.verified(token)
            if not snapshot.facts or len(snapshot.facts)!=sum(f.state in ACCEPTED for f in session.facts.values()):
                invalid("Resolve linked facts before publication")
            return snapshot

    def verified(self,token):
        with self.lock:
            return self.get(token).verified(token)

    def script(self,token,request):
        snapshot = self.verified(token)
        if snapshot.revision!=request.revision:
            raise HTTPException(409,"Stale review. Reload before generating a script.")
        scenes = []
        for f in snapshot.facts:
            if f.symptom_id or f.assertion not in (None,"documented"):
                continue
            parts = [f]
            if f.measurement:
                lab = f.measurement
                narration = " ".join((lab.name,(lab.qualifier or "")+lab.value,lab.unit))
            else:
                parts += [x for x in snapshot.facts if x.symptom_id==f.fact_id]
                narration = " · ".join(x.text for x in parts)
            scenes.append(VerifiedScene(scene=len(scenes)+1,narration=narration,
                                        fact_ids=[x.fact_id for x in parts],sources=[x.source for x in parts]))
        if not scenes:
            invalid("There are no accepted current facts for narration")
        return VerifiedScript(review_id=token,revision=snapshot.revision,language=request.language,scenes=scenes)
