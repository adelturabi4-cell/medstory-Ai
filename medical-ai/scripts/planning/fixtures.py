"""Isolated fictional contract examples. Never writes a review or submits a decision."""
import hashlib
import json
from pathlib import Path
from time import perf_counter

from medstory.gateway import VerifiedFact, VerifiedFacts, SourceRef, Measurement
from medstory.planning import PlanningRequest, understand, plan

OUT = Path("docs/audit/planning")
FIXTURES = {
    "english": [
        ("condition","Type 2 diabetes mellitus","documented","t2d"),
        ("condition","chronic kidney disease","documented","ckd"),
        ("symptom_type","fatigue","documented",None),
        ("duration","for three weeks","documented","f3"),
        ("symptom_type","burning pain","documented",None),
        ("location","soles of both feet","documented","f5"),
        ("pain_severity","3/10","documented","f5"),
        ("laboratory","HbA1c 8.2 % 4.0 - 5.6",None,("HbA1c","8.2","%",["4.0","5.6"])),
        ("laboratory","eGFR 43 mL/min/1.73 m2",None,("eGFR","43","mL/min/1.73 m2",None)),
        ("symptom_type","nausea","negated",None),
        ("follow_up","Review the recorded laboratory results with the treating clinician.",None,None)
    ],
    "arabic": [
        ("condition","احتشاء عضلة القلب","documented","myocardial_infarction"),
        ("condition","سكتة دماغية إقفارية","historical","ischemic_stroke"),
        ("symptom_type","ألم","documented",None),
        ("location","الصدر","documented","f3"),
        ("pain_severity","شديد","documented","f3"),
        ("duration","منذ ساعتين","documented","f3"),
        ("laboratory","البوتاسيوم ٤٫٤ mmol/L ٣٫٥ - ٥٫١",None,("البوتاسيوم","٤٫٤","mmol/L",["٣٫٥","٥٫١"])),
    ],
    "stroke": [
        ("condition","Ischemic stroke","documented","ischemic_stroke"),
        ("symptom_type","weakness","documented",None),
        ("location","left arm","documented","f2"),
        ("duration","for two days","documented","f2"),
        ("event_date","2026-02-06",None,None),
    ],
    "lab_only": [
        ("laboratory","Fasting glucose 92 mg/dL",None,("Fasting glucose","92","mg/dL",None)),
        ("laboratory","Potassium 4.7 mmol/L 3.5 - 5.1",None,("Potassium","4.7","mmol/L",["3.5","5.1"])),
    ]
}


def fixture(name):
    rows = FIXTURES[name]
    text = "\n".join(item[1] for item in rows)
    source_id = "fictional-contract-"+name
    digest = hashlib.sha256(text.encode()).hexdigest()
    facts = []
    pos = 0
    for i,(kind,quote,status,aux) in enumerate(rows,1):
        ref = SourceRef(source_id=source_id,page=1,start=pos,end=pos+len(quote),
                        method="pdf_text",document_sha256=digest)
        pos = ref.end+1
        measurement = None
        if kind=="laboratory":
            test,value,unit,interval = aux
            measurement = Measurement(name=test,value=value,unit=unit,reference_interval=interval,
                                      reference_unit=None,flag=None,qualifier=None)
        facts.append(VerifiedFact(fact_id=f"f{i}",label=kind,assertion=status,state="verified",
                     condition_id=aux if kind=="condition" else None,
                     symptom_id=aux if isinstance(aux,str) and aux.startswith("f") else None,
                     text=quote if not measurement else None,measurement=measurement,source=ref))
    return VerifiedFacts(review_id="test-fixture",revision=1,facts=facts),text


def run():
    OUT.mkdir(exist_ok=True,parents=True)
    results = []
    for name in FIXTURES:
        data,text = fixture(name)
        req = PlanningRequest(revision=data.revision)
        started = perf_counter()
        info = understand(data)
        plan_out = plan(data,req)
        elapsed = 1000*(perf_counter()-started)
        count = 0
        for scene in plan_out.scenes:
            assert scene.patient_fact_ids or scene.medical_evidence_ids
            if scene.scene_type=="laboratory":
                measurement = next(f.measurement for f in data.facts if f.fact_id==scene.patient_fact_ids[0])
                for language in (scene.narration_en,scene.narration_ar):
                    for val in [measurement.value,measurement.unit,*(measurement.reference_interval or [])]:
                        assert val in language
                        count += 1
        result = dict(name=name,fixture_only=True,source=text,understanding=info.model_dump(),video_plan=plan_out.model_dump())
        (OUT/(name+"-fixture.json")).write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf8")
        results.append(dict(name=name,scenes=len(plan_out.scenes),evidence=len(plan_out.evidence),
                            numerical_and_unit_checks=count,combined_ms=round(elapsed,3)))
    print(results)
    (OUT/"fixture-results.json").write_text(json.dumps(results,indent=2),encoding="utf8")


if __name__=="__main__":
    run()
