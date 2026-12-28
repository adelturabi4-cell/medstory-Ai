import pytest

from medstory.conditions import observations
from medstory.evidence import baseline, condition_mentions
from medstory.timeline import Source, timeline


@pytest.mark.parametrize("name,cid,region", [
    ("cerebral infarction", "ischemic_stroke", "brain"),
    ("السكتة الدماغية الإقفارية", "ischemic_stroke", "brain"),
    ("myocardial infarction", "myocardial_infarction", "heart"),
    ("نوبة قلبية", "myocardial_infarction", "heart"),
    ("CKD", "ckd", "kidneys"), ("مرض الكلى المزمن", "ckd", "kidneys"),
    ("Type 2 diabetes mellitus", "t2d", None), ("السكري من النوع الثاني", "t2d", None),
])
def test_reference_links(name, cid, region):
    text = "2026-01-01 " + name + "."
    matches = condition_mentions(text)
    assert len(matches) == 1
    m = matches[0]
    assert m["condition_id"] == cid and m["educational_anatomy"]["region"] == region
    assert m["text"] == text[m["start"]:m["end"]] == name
    assert m["status"] == "unverified_mention"


@pytest.mark.parametrize("text", [
    "Chest pain radiating to the left arm. Troponin 8 ng/L.",
    "Facial weakness and slurred speech", "eGFR 40 mL/min/1.73m²",
    "HbA1c 9.1% and frequent urination", "عطش وتعب وكثرة التبول",
    "hemorrhagic stroke and type 1 diabetes", "stroke. diabetes. kidney pain.", "mi miles",
])
def test_never_diagnose(text):
    assert not condition_mentions(text)
    assert all(item["label"] != "condition" for item in baseline(text))


def test_qualifiers_and_explicit_grades():
    assert "negation_in_context" in condition_mentions("لا يوجد احتشاء عضلة القلب")[0]["flags"]
    assert "uncertainty_in_context" in condition_mentions("Possible ischemic stroke.")[0]["flags"]
    assert "family_in_context" in condition_mentions("Family history of CKD.")[0]["flags"]
    assert "ambiguous_abbreviation" in condition_mentions("MI")[0]["flags"]
    for text in ("Pain in chest and arm.", "Pain on 5/10/2024.", "Severe cough.", "ألم في الصدر."):
        assert not {s["label"] for s in baseline(text)} & {"pain_severity", "spread"}
    text = "ألم في الصدر ٧/١٠ منذ يومين يمتد إلى الذراع"
    assert {s["label"] for s in baseline(text)} >= {"body_region", "location", "duration",
                                                     "symptom_type", "pain_severity", "spread"}


def test_source_dates_and_lab_offsets():
    doc = "2025-02-03 CKD. eGFR 43 mL/min/1.73m²\n٢٠٢٤-١٢-٠١ HbA1c 7.1% T2D\n2024-02-31\n2021-01-01 and 2023-01-01"
    sources = [Source(source_id="doc", source_kind="document", page=2, text=doc),
               Source(source_id="p", source_kind="patient", text="No pain")]
    events = timeline(sources)
    assert [e["date_basis"] for e in events] == ["text_date_unconfirmed", "text_date_unconfirmed",
                                                "invalid", "ambiguous", "unknown"]
    assert events[0]["event_date"] == "2024-12-01"
    for event in events[:2]:
        assert event["page"] == 2 and event["source_id"] == "doc"
        for item in event["observations"] + event["condition_mentions"]:
            assert doc[item["start"]:item["end"]] == item["text"]
    assert events[0]["observations"][0]["text"] == "HbA1c 7.1%"
    assert observations("ECG and troponin 3 ng/L")[1]["text"] == "troponin 3 ng/L"


@pytest.mark.parametrize("text", ["Severe weakness and chest pain.", "Pain with severe cough.",
                                  "Mild swelling, chest pain.", "سعال شديد مع ألم في الصدر"])
def test_unrelated_grade_abstains(text):
    assert all(m["label"] != "pain_severity" for m in baseline(text))


def test_neural_candidates_cannot_invent_condition_or_rating():
    from medstory.evidence import decode
    from medstory.schema import LABELS
    # Simulate a classifier trying to tag every token as every category.
    labels = [[1] * len(LABELS)] * 2
    result = decode("Chest pain", [(0, 5), (6, 10)], labels, labels)
    assert not {item["label"] for item in result} & {"condition", "spread", "pain_severity"}
