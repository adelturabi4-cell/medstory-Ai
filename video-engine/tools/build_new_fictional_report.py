"""Create and review a completely new fictional report through the frozen MedStory AI pipeline."""
from pathlib import Path
import hashlib
import json
import sys

import pymupdf
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
MEDSTORY_ROOT = ROOT.parent/'medical-ai'
sys.path.insert(0, str(MEDSTORY_ROOT))

from medstory.api import create_app
from medstory.experimental import ExperimentalExtractor, SETTINGS
from medstory.gateway import LAB_FIELDS

OUT = ROOT / "cases" / "fictional-t2d-ckd-847"
OUT.mkdir(parents=True, exist_ok=True)

LINES = [
    "FICTIONAL MEDICAL REPORT - SIMULATED TEST ONLY",
    "Patient: Fictional Patient MED-NEW-847",
    "Demographics: 43-year-old woman",
    "Documented conditions: Type 2 diabetes mellitus.",
    "Documented condition: Chronic kidney disease.",
    "Symptoms: Increased thirst and frequent urination for six weeks.",
    "Fatigue and intermittent blurred vision are also documented.",
    "No chest pain is documented.",
    "Laboratory findings:",
    "HbA1c 8.2% (4.0 - 5.6)",
    "Fasting glucose 172 mg/dL (70 - 99)",
    "Serum creatinine 1.7 mg/dL (0.6 - 1.1)",
    "eGFR 48 mL/min/1.73m2 (90 - 120)",
]

EXPECTED = {
    "Type 2 diabetes mellitus": "documented",
    "Chronic kidney disease": "documented",
    "Increased thirst": "documented",
    "frequent urination": "documented",
    "for six weeks": "documented",
    "Fatigue": "documented",
    "blurred vision": "documented",
    "chest pain": "negated",
}

LABS = {
    "HbA1c": ("8.2", "%", ["4.0", "5.6"]),
    "Fasting glucose": ("172", "mg/dL", ["70", "99"]),
    "Serum creatinine": ("1.7", "mg/dL", ["0.6", "1.1"]),
    "eGFR": ("48", "mL/min/1.73m2", ["90", "120"]),
}


def post(client, route, **kwargs):
    response = client.post(route, **kwargs)
    response.raise_for_status()
    return response.json()["data"]


def build():
    PDF = OUT / "fictional-medical-report.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=750, height=700)
        y = 42
        for line in LINES:
            page.insert_text((38, y), line, fontsize=16)
            y += 43
        pdf_bytes = doc.tobytes()
    PDF.write_bytes(pdf_bytes)

    app = create_app(experimental=lambda: ExperimentalExtractor(dict(SETTINGS, device="cpu")))
    with TestClient(app) as client:
        document = post(
            client,
            "/v1/documents",
            files={"file": (PDF.name, pdf_bytes, "application/pdf")},
            data={"source_id": "MED-NEW-847", "language": "en", "fact_review": "true", "mode": "experimental"},
        )
        review_id = document["review_id"]
        route = f"/v1/fact-reviews/{review_id}"
        pages = [dict(page=x["page"], text=x["text"]) for x in document["pages"]]

        (OUT / "extracted_medical_information.json").write_text(
            json.dumps(document, ensure_ascii=False, indent=2), "utf-8"
        )

        source_review = dict(revision=0, complete=True, source_checked=True, pages=pages)
        review = post(client, route + "/source-review", json=source_review)

        decisions = []
        candidates = sorted(review["candidates"], key=lambda item: (item["start"] if "start" in item else 0, item["fact_id"]))
        for candidate in candidates:
            measurement = candidate.get("measurement")
            approved = False
            correction = None

            if measurement:
                name = measurement.get("name")
                if name in LABS:
                    expected_value, expected_unit, expected_range = LABS[name]
                    if (
                        measurement.get("value") == expected_value
                        and measurement.get("unit") == expected_unit
                        and measurement.get("reference_interval") == expected_range
                    ):
                        approved = True
                    else:
                        approved = False
                        correction = {
                            "value": expected_value,
                            "qualifier": measurement.get("qualifier"),
                            "unit": expected_unit,
                            "reference_interval": expected_range,
                        }
            else:
                text = (candidate.get("text") or "").strip()
                for needle, expected_action in EXPECTED.items():
                    if text.casefold() == needle.casefold():
                        approved = expected_action in {"documented", "negated"}
                        break

            decision = {
                "revision": review["revision"],
                "fact_id": candidate["fact_id"],
                "action": "verified" if approved and not candidate.get("blocked") else "rejected",
                "source_checked": True,
            }
            if measurement and decision["action"] == "verified":
                decision["checked_fields"] = sorted(LAB_FIELDS)
            if correction:
                decision["correction"] = correction

            review = post(client, route + "/decisions", json=decision)
            decisions.append(decision)

        facts = client.get("/v1/verified-facts/" + review_id).json()["data"]
        facts["review_id"] = "fictional-t2d-ckd-847"
        (OUT / "verified_facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=2), "utf-8")

        plan = post(client, route + "/publication", json={"revision": facts["revision"]})
        (OUT / "medical_story.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), "utf-8")

        source = {
            "fictional": True,
            "simulated_review": True,
            "clinical_validation": False,
            "source_id": "MED-NEW-847",
            "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
            "pages": pages,
            "source_review": source_review,
            "decisions": decisions,
        }
        (OUT / "source.json").write_text(json.dumps(source, ensure_ascii=False, indent=2), "utf-8")

        request = {
            "languages": ["en", "ar"],
            "video_plan": plan,
            "verified_facts": facts,
            "source": source,
        }
        (OUT / "media_request.json").write_text(json.dumps(request, ensure_ascii=False, indent=2), "utf-8")

        print(json.dumps({
            "pdf": str(PDF),
            "review_id": review_id,
            "facts": len(facts["facts"]),
            "decisions": len(decisions),
            "scenes": len(plan["scenes"]),
            "accepted_facts": [
                fact["text"] if fact.get("text") else fact["measurement"]["name"]
                for fact in facts["facts"]
            ],
        }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    build()
