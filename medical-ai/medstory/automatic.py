"""Conservative decisions for source-checked reviews. The gateway remains the only writer."""
from collections import defaultdict
import re

from fastapi import HTTPException

from .body_map import lookup
from .gateway import ACCEPTED, LAB_FIELDS, Decision
from .laboratory import NAMES, canonical


def conflicts(facts):
    """Compare assertions by concept across pages, including equivalent lab names."""
    groups = defaultdict(list)
    for fact in facts:
        if fact.measurement:
            lab = fact.measurement
            name = next((kind for kind, pattern in NAMES if pattern.fullmatch(lab.name)), lab.name.casefold())
            groups["lab", name].append(fact)
        elif fact.label in ("condition", "symptom_type"):
            name = fact.condition_id or " ".join(fact.text.casefold().split())
            if name in ("pain", "ألم", "وجع", "الم", "آلام", "ache", "aches", "hurts"):
                name = "pain"
            groups[fact.label, name].append(fact)
    result = set()
    for group in groups.values():
        if group[0].measurement:
            values = {(f.measurement.value, canonical(f.measurement.unit or ""), f.measurement.qualifier)
                      for f in group if f.measurement.value}
            conflict = len(values) > 1
        else:
            assertions = {f.assertion for f in group}
            conflict = "documented" in assertions and bool(assertions & {"negated", "uncertain"})
        if conflict:
            result.update(f.fact_id for f in group)
    return result


def exclusion(fact, session, pages, mentions, conflicts):
    ref = fact.source
    page = pages.get(ref.page)
    if (not page or ref.source_id != session.report["source_id"] or ref.document_sha256 != session.checksum
            or ref.method != page["method"] or not 0 <= ref.start < ref.end <= len(page["text"])
            or page["text"][ref.start:ref.end] != fact.original_quote):
        return "source_mismatch"
    if fact.fact_id in conflicts or fact.symptom_id in conflicts:
        return "conflicting_information"
    if fact.symptom_id and session.facts[fact.symptom_id].state not in ACCEPTED:
        return "excluded_symptom"
    if fact.assertion in ("uncertain", "negated", "family_history", "historical", "unknown"):
        return fact.assertion
    if fact.blocked:
        return fact.blocked[0]
    if fact.issues:
        return fact.issues[0]
    if fact.state != "extracted" or ref.method not in ("pdf_text", "transcription"):
        return "manual_review_required"
    if fact.measurement:
        lab = fact.measurement
        from .clinical import DENIAL, DOUBT, FAMILY, HISTORY
        line = page["text"][page["text"].rfind("\n",0,ref.start)+1:].split("\n",1)[0]
        if any(pattern.search(line) for pattern in (DENIAL, DOUBT, FAMILY, HISTORY)) or re.search(r"[?؟]", line):
            return "uncertain_context"
        fields = [lab.name, lab.value, lab.unit, lab.qualifier, lab.flag, lab.reference_unit,
                  *(lab.reference_interval or [])]
        if not lab.value or not lab.unit or any(x and x not in fact.original_quote for x in fields):
            return "incomplete_measurement"
        return None
    if fact.assertion != "documented" or fact.text != fact.original_quote:
        return "unsupported_assertion"
    mention = mentions.get((ref.page, ref.start, ref.end, fact.label))
    if not mention or mention.get("confidence") is not None:
        return "unconfirmed_model_prediction"
    if set(mention["flags"]) & {"uncertainty_in_context", "negation_in_context", "family_in_context",
                               "history_in_context", "ambiguous_abbreviation"}:
        return "uncertain_context"
    if fact.label=="symptom_type" and any(
            o["review_required"] and o["symptom"]["start"]==ref.start
            for o in page["clinical_observations"]):
        return "ambiguous_symptom"
    if fact.label in ("location", "spread") and not lookup(fact.text):
        return "unmapped_location"
    return None


def decide_all(session):
    """Called under the gateway lock. Each decision uses the current revision and normal validation."""
    pages = {p["page"]: p for p in session.report["pages"]}
    mentions = {(p["page"], m["start"], m["end"], m["label"]): m
                for p in pages.values() for m in p["mentions"] or []}
    conflicting = conflicts(session.facts.values())
    candidates = sorted(session.facts.values(), key=lambda f: bool(f.symptom_id))
    for fact in candidates:
        if fact.state in ACCEPTED or fact.state == "rejected":
            continue
        reason = exclusion(fact, session, pages, mentions, conflicting)
        lab = fact.measurement is not None
        if not reason:
            try:
                session.decide(Decision(revision=session.revision, fact_id=fact.fact_id, action="verified",
                                        source_checked=True, decimal_checked=lab,
                                        checked_fields=sorted(LAB_FIELDS) if lab else []))
            except HTTPException as exc:
                if exc.status_code != 422:
                    raise
                reason = "medical_validation_failed"
        if reason:
            session.decide(Decision(revision=session.revision, fact_id=fact.fact_id,
                                    action="rejected", source_checked=True))
        session.automatic[fact.fact_id] = reason
