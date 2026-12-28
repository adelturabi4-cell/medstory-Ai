"""Conservative chronology. A date mention is not necessarily the date of symptom onset."""
from datetime import date
import re
import unicodedata

from pydantic import Field, field_validator, model_validator

from .schema import Identifier, SourceKind, Strict, Text
from .conditions import observations
from .evidence import condition_mentions

ISO = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")


class Source(Strict):
    source_id: Identifier
    source_kind: SourceKind
    page: int | None = Field(default=None, ge=1)
    text: Text
    event_date: str | None = None

    @field_validator("event_date")
    @classmethod
    def check_date(cls, value):
        if value is not None and (not ISO.fullmatch(value) or date.fromisoformat(value).isoformat() != value):
            raise ValueError("Expected YYYY-MM-DD")
        return value


class TimelineRequest(Strict):
    sources: list[Source] = Field(min_length=1, max_length=60)

    @model_validator(mode="after")
    def unique_pages(self):
        keys = {(s.source_id, s.page) for s in self.sources}
        if len(keys) != len(self.sources) or sum(len(s.text) for s in self.sources) > 100000:
            raise ValueError("Use unique source/page pairs and at most 100,000 total characters")
        return self


def extract_date(text):
    candidates = ISO.findall(text)
    if len(candidates) != 1:
        return None, "ambiguous" if candidates else "unknown"
    raw = candidates[0]
    normalized = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in raw)
    try:
        return date.fromisoformat(normalized).isoformat(), "text_date_unconfirmed"
    except ValueError:
        return None, "invalid"


def timeline(sources):
    events = []
    for source in sources:
        for m in re.finditer(r"[^\r\n]+", source.text):
            quote = m.group()
            if not quote.strip():
                continue
            when, basis = extract_date(quote)
            if source.event_date:
                when, basis = source.event_date, "provided"
            events.append(dict(source_id=source.source_id, source_kind=source.source_kind,
                               page=source.page, start=m.start(), end=m.end(), text=quote,
                               event_date=when, date_basis=basis,
                               condition_mentions=condition_mentions(quote, m.start()),
                               observations=observations(quote, m.start())))
    return sorted(events, key=lambda event: (event["event_date"] is None, event["event_date"] or ""))
