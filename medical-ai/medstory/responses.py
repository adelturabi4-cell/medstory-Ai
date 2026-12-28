"""OpenAPI response contracts shared with clients."""
from typing import Generic, Literal, TypeVar
from typing_extensions import NotRequired, TypedDict

from .schema import Label, SourceKind, Strict

T = TypeVar("T")


class Problem(TypedDict):
    code: str
    message: str


class Result(Strict, Generic[T]):
    ok: bool
    mode: str
    data: T | None
    error: Problem | None
    notice: str


class Health(TypedDict):
    status: str
    model_status: Literal["trained", "synthetic_demo", "missing", "load_error", "experimental"]
    model_ready: bool
    device: str | None
    epoch: int | None
    ocr_ready: bool
    ollama_enabled: bool
    baseline_available: bool


class Anatomy(TypedDict):
    system: str
    region: str | None


class CatalogEntry(TypedDict):
    name: dict[str, str]
    aliases: list[str]
    anatomy: Anatomy
    definition: dict[str, str]
    reference: str


class CatalogResponse(TypedDict):
    conditions: dict[str, CatalogEntry]
    scope: Literal["general_education"]


class Quote(TypedDict):
    start: int
    end: int
    text: str


class Mention(Quote):
    label: Label
    context: str
    flags: list[str]
    confidence: float | None
    status: Literal["unverified_mention"]
    condition_id: NotRequired[str]
    educational_anatomy: NotRequired[Anatomy]
    method: NotRequired[Literal["literal_dictionary"]]
    assertion: NotRequired[Literal["documented","negated","uncertain","historical","family_history","unknown"]]


class Cell(Quote):
    box: NotRequired[list[float]]


class Laboratory(Quote):
    kind: str
    name: str
    value: str | None
    qualifier: str | None
    unit: str | None
    reference_interval: list[str] | None
    reference_unit: str | None
    flag: str | None
    comparison: Literal["unavailable","above","below","within"]
    page: int
    cells: list[Cell]
    review_required: bool
    issues: list[str]


class ClinicalObservation(TypedDict):
    page: int
    symptom: Mention
    assertion: str
    location: Mention | None
    additional_locations: NotRequired[list[Mention]]
    duration: Mention | None
    severity: Mention | None
    pain_score: Mention | None
    spread: Mention | None
    review_required: bool


class Section(TypedDict):
    start: int
    end: int
    kind: str


class Observation(Quote):
    kind: str
    method: Literal["literal_rules"]
    status: Literal["unverified_mention"]


class Symptoms(TypedDict):
    source_id: str
    source_kind: Literal["patient"]
    text: str
    mentions: list[Mention]
    condition_mentions: list[Mention]
    clinical_observations: list[ClinicalObservation]


class OCRWord(TypedDict):
    text: str
    start: int | None
    end: int | None
    box: list[float]
    confidence: float | None


class OCRReading(TypedDict):
    engine: str
    raw_text: str
    text: str
    confidence: int | None
    words: list[OCRWord]


class OCREvidence(TypedDict):
    engine: str
    angle: float
    width: int
    height: int
    warnings: list[str]
    readings: list[OCRReading]


class PageQuality(TypedDict):
    warnings: list[str]
    native_text: str | None
    recovered_text: str | None
    requires_source_review: bool
    classification: str


class Page(TypedDict):
    quality: NotRequired[PageQuality]
    ocr_evidence: NotRequired[OCREvidence]
    page: int
    text: str
    method: Literal["ocr", "pdf_text","transcription"]
    ocr_confidence: int | None
    needs_review: bool
    mentions: list[Mention] | None
    condition_mentions: list[Mention]
    observations: list[Observation]
    layout: list[list[Cell]]
    sections: list[Section]
    laboratory: list[Laboratory]
    clinical_observations: list[ClinicalObservation]


class Event(Quote):
    source_id: str
    source_kind: SourceKind
    page: int | None
    event_date: str | None
    date_basis: Literal["text_date_unconfirmed", "unknown", "invalid", "ambiguous", "provided"]
    condition_mentions: list[Mention]
    observations: list[Observation]


class Timeline(TypedDict):
    events: list[Event]


class Report(Timeline):
    review_id: NotRequired[str]
    source_id: str
    source_kind: Literal["document"]
    pages: list[Page]


class Gloss(TypedDict):
    term: str
    plain: str
    start: int
    end: int


class Citation(TypedDict):
    start: int
    end: int
    quote: str
    page: int | None
    source_id: str
    source_kind: SourceKind
    event_date: str | None


class Definition(TypedDict):
    term: str
    condition_id: str
    general_meaning: str
    reference: str
    scope: Literal["general_education"]
    anatomy: Anatomy


class Explanation(TypedDict):
    warnings: list[str]
    corrections: list[dict]
    source: Citation
    simplified: str
    glossary: list[Gloss]
    question: str
    condition_mentions: list[Mention]
    educational_definitions: list[Definition]


class Scene(Explanation):
    scene: int
    visual: Literal["terms", "timeline", "source_card"]
    narration: str
    captions: str
    estimated_seconds: int


class Education(TypedDict):
    language: Literal["ar", "en"]
    generator: str
    review_required: bool


class EducationResponse(Education):
    explanations: list[Explanation]


class VideoResponse(Education):
    scope: Literal["general_education"]
    scenes: list[Scene]
