from pathlib import Path

import pytest

from medstory.engine import prepare
from medstory.evidence import postprocess, raw_spans
from medstory.schema import Config, LABELS
from scripts.audit_decoder import reconstruct


def candidates(text, label, phrase):
    start = text.index(phrase)
    tags = [[0] * len(LABELS)]
    tags[0][LABELS.index(label)] = 1
    return raw_spans(text, [(start, start + len(phrase))], tags, [[.74] * len(LABELS)])


@pytest.mark.parametrize("label,phrase", [
    ("symptom_type", "intermittent double vision"),
    ("symptom_type", "تلعثم بالكلام"),
    ("duration", "since early spring"),
    ("duration", "من مبارح بالليل"),
    ("location", "behind the left ear"),
    ("location", "بالجهة اليمنى من الفك"),
    ("body_region", "forearm"),
    ("body_region", "بالرسغ"),
    ("spread", "radiates to the forearm"),
    ("spread", "وبمتد للفك"),
])
def test_unfamiliar_source_phrases(label, phrase):
    text = "Possible " + phrase + "."
    accepted, excluded = postprocess(text, candidates(text, label, phrase))
    assert not excluded
    item, = accepted
    assert item["text"] == phrase and item["context"] == text
    assert item["confidence"] == .74 and item["status"] == "unverified_mention"
    assert {"review_required", "uncertainty_in_context", "outside_baseline_vocabulary"} <= set(item["flags"])
    assert "condition_id" not in item


@pytest.mark.parametrize("text,label,phrase", [
    ("Weakness in left hand", "condition", "Weakness"),
    ("No stroke", "condition", "stroke"),
    ("Possible CKD", "condition", "K"),
    ("Mild nausea", "pain_severity", "Mild"),
    ("دوخة خفيفة", "pain_severity", "خفيفة"),
    ("ألم وسعال شديد", "pain_severity", "شديد"),
    ("Pain on 5/10/2024", "pain_severity", "5/10"),
    ("Chest and arm", "spread", "Chest and arm"),
    ("Pain radiates to", "spread", "radiates to"),
    ("ألم يمتد إلى", "spread", "يمتد إلى"),
])
def test_unsafe_candidates_have_explicit_rejection(text, label, phrase):
    accepted, excluded = postprocess(text, candidates(text, label, phrase))
    assert not accepted and len(excluded) == 1 and excluded[0]["reason"]


def test_condition_context_and_source():
    text = "No ischemic stroke. Possible CKD."
    accepted, _ = postprocess(text, candidates(text, "condition", "ischemic stroke"))
    assert accepted[0]["condition_id"] == "ischemic_stroke"
    assert "negation_in_context" in accepted[0]["flags"]
    assert accepted[0]["context"] == "No ischemic stroke."
    with pytest.raises(ValueError):
        postprocess("Different source", candidates(text, "condition", "CKD"))


@pytest.mark.parametrize("text,grade", [
    ("صار عندي وجع خفيف بالكتف", "خفيف"),
    ("ألم بالركبة من مبارح، شدته ٤/١٠", "٤/١٠"),
    ("Pain in my wrist, pain score 6/10", "6/10"),
])
def test_explicit_pain_rating(text, grade):
    accepted, rejected = postprocess(text, candidates(text, "pain_severity", grade))
    assert not rejected and accepted[0]["text"] == grade


def test_gold_reconstruction():
    cfg = Config.model_validate_json(Path("configs/pilot.json").read_bytes())
    splits, _, _ = prepare(cfg)
    for corpus in splits.values():
        raw, accepted, rejected = reconstruct(corpus)
        assert not rejected
        for record, before, after in zip(corpus.records, raw, accepted, strict=True):
            expected = sorted((s.label, s.start, s.end, s.text) for s in record.spans)
            for values in (before, after):
                assert sorted((s["label"], s["start"], s["end"], s["text"]) for s in values) == expected
            assert sorted((s["start"], s["condition_id"]) for s in after if s["label"] == "condition") == [
                (s.start, s.condition_id) for s in sorted(record.spans, key=lambda s: s.start)
                if s.label == "condition"]
