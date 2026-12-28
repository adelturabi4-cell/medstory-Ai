"""Acceptance test for DEMO-EN-021 only. A private ASGI app owns the synthetic review."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient
from medstory.api import create_app
from medstory.experimental import ExperimentalExtractor, SETTINGS
from medstory.gateway import LAB_FIELDS, VerifiedFacts
from medstory.planning import VideoPlan, Understanding, validate
from medstory.explanations import ExplanationResult, validate_explanation

PDF = Path("data/integration/MedStory-Sample-Report.pdf")
DEST = Path("docs/audit/acceptance/DEMO-EN-021.json")
SHA = "e0f2c34db587ff5af6fd0f732a3808625b2b6eed42ad924644ed08310c72af18"
# Independent reading of the printed PDF. Nothing from the generator supplies the expected values.
EXPECTED = [
    ("condition","Type 2 diabetes mellitus","documented",None),
    ("condition","chronic kidney disease","documented",None),
    ("symptom_type","fatigue","documented",None),
    ("duration","for three weeks","documented","f3"),
    ("symptom_type","tingling","documented",None),
    ("location","both feet","documented","f5"),
    ("body_region","feet","documented","f5"),
    ("duration","for ten days","documented","f5"),
    ("pain_severity","Mild","documented","f10"),
    ("symptom_type","burning pain","documented",None),
    ("body_region","soles","documented","f10"),
    ("location","soles of both feet","documented","f10"),
    ("body_region","feet","documented","f10"),
    ("pain_severity","3/10","documented","f10"),
    ("duration","for five days","documented","f10"),
    ("body_region","chest","negated",None),
    ("location","chest","negated",None),
    ("symptom_type","chest pain","negated",None),
    ("symptom_type","shortness of breath","negated",None),
    ("condition","myocardial infarction","uncertain",None),
    ("condition","ischemic stroke","uncertain",None),
    ("laboratory","HbA1c",None,None),
    ("laboratory","Fasting glucose",None,None),
    ("laboratory","Serum creatinine",None,None),
    ("laboratory","eGFR",None,None),
    ("laboratory","Potassium",None,None),
    ("event_date","2025-11-18",None,None),
    ("follow_up","Review the recorded laboratory results with the treating clinician.",None,None)
]
LABS = {
    "HbA1c":("8.2","%",["4.0","5.6"],"above"),
    "Fasting glucose":("155","mg/dL",["70","99"],"above"),
    "Serum creatinine":("1.8","mg/dL",["0.7","1.3"],"above"),
    "eGFR":("43","mL/min/1.73 m2",None,"unavailable"),
    "Potassium":("4.7","mmol/L",["3.5","5.1"],"within")
}
BLOCKED = {"f16":"unsupported_association","f17":"unsupported_association",
           "f20":"unresolved_or_nonpatient_assertion","f21":"unresolved_or_nonpatient_assertion"}
NESTED = {"f7":"f6","f11":"f12","f13":"f12","f16":"f18","f17":"f18"}
CIDS = {"f1":"t2d","f2":"ckd","f20":"myocardial_infarction","f21":"ischemic_stroke"}
CONTEXT = {
    "f3":"fatigue for three weeks","f5":"tingling in both feet for ten days",
    "f10":"Mild burning pain in the soles of both feet, rated 3/10, for five days.",
    "f18":"The patient denies chest pain and shortness of breath.",
    "f20":"No confirmed myocardial infarction or ischemic stroke is documented.",
    "f1":"Documented conditions: Type 2 diabetes mellitus and chronic kidney disease."
}


def audit(review):
    page, = review["report"]["pages"]
    text = page["text"]
    facts = review["candidates"]
    assert len(facts)==len(EXPECTED)==28 and review["revision"]==0
    by_id = {f["fact_id"]:f for f in facts}
    assert len(by_id)==28
    assert len({(f["label"],f["source"]["start"],f["source"]["end"]) for f in facts})==28
    rows = []
    for i,(f,expected) in enumerate(zip(facts,EXPECTED,strict=True),1):
        key = "f"+str(i)
        source = f["source"]
        quote = text[source["start"]:source["end"]]
        assert f["fact_id"]==key and f["original_quote"]==quote
        assert source["page"]==1 and source["document_sha256"]==SHA and source["method"]=="pdf_text"
        lab = f["measurement"]
        assert (f["label"],lab["name"] if lab else quote,f["assertion"],f["symptom_id"])==expected
        assert f["condition_id"]==CIDS.get(key)
        assert f["blocked"]==([BLOCKED[key]] if key in BLOCKED else [])
        if lab:
            value,unit,bounds,comparison = LABS[lab["name"]]
            assert (lab["value"],lab["unit"],lab["reference_interval"])==(value,unit,bounds)
            assert all(lab[k] is None for k in ("qualifier","reference_unit","flag"))
            row = next(r for r in page["laboratory"] if r["name"]==lab["name"])
            assert row["comparison"]==comparison and not row["issues"]
        if key in NESTED:
            host = by_id[NESTED[key]]["source"]
            assert host["start"]<=source["start"]<source["end"]<=host["end"]
        context_id = f["symptom_id"] or {"f2":"f1","f19":"f18","f21":"f20","f16":"f18","f17":"f18"}.get(key,key)
        if context_id in CONTEXT:
            first = text.index(CONTEXT[context_id])
            assert first<=source["start"]<source["end"]<=first+len(CONTEXT[context_id])
        rows.append(dict(fact_id=key,source_match=True,overlap=NESTED.get(key),
                         decision="pending" if key in BLOCKED else "simulated_verified",
                         reason=BLOCKED.get(key),label=f["label"],quote=quote.replace("\n"," "),
                         assertion=f["assertion"],linked_symptom=f["symptom_id"]))
    assert "Age: 58 (fictional)" in text and "No new medication or treatment instruction" in text
    return rows


def check_outputs(snapshot,info,base,qwen):
    validate(base,info)
    validate_explanation(qwen,snapshot)
    assert len(base.scenes)==len(qwen.video_plan.scenes)==23
    assert len(qwen.checks)==46
    facts = {x.fact_id:x for x in snapshot.facts}
    for video in (base,qwen.video_plan):
        assert Counter(s.scene_type for s in video.scenes)=={
            "date":1,"documented_condition":2,"organ_function":2,"disease_mechanism":2,
            "symptom":3,"negation":2,"laboratory":5,"lab_education":5,"follow_up":1}
        used = {id for s in video.scenes for id in s.patient_fact_ids}
        assert used==set(facts)-{"f7","f11","f13"} and not used.intersection(BLOCKED)
        assert all(s.source_references==[facts[i].source for i in s.patient_fact_ids] for s in video.scenes)
        assert all(s.patient_fact_ids or s.medical_evidence_ids for s in video.scenes)
        assert {id for s in video.scenes for id in s.medical_evidence_ids}=={e.id for e in info.evidence}
        assert not any("stroke" in e.id or "infarction" in e.id for e in video.evidence)
        for s in video.scenes:
            if s.scene_type=="laboratory":
                lab = facts[s.patient_fact_ids[0]].measurement
                value,unit,bounds,comparison = LABS[lab.name]
                assert s.comparison==comparison
                for sentence in (s.narration_en,s.narration_ar):
                    assert all(x in sentence for x in [value,unit,*(bounds or [])])
            if s.scene_type=="symptom":
                assert set(s.patient_fact_ids) in ({"f3","f4"},{"f5","f6","f8"},{"f9","f10","f12","f14","f15"})
    return dict(template_seconds=sum(s.duration_seconds for s in base.scenes),
                qwen_seconds=sum(s.duration_seconds for s in qwen.video_plan.scenes),
                changed_en=sum(a.narration_en!=b.narration_en for a,b in zip(base.scenes,qwen.video_plan.scenes)),
                changed_ar=sum(a.narration_ar!=b.narration_ar for a,b in zip(base.scenes,qwen.video_plan.scenes)),
                fallback_count=sum(c.result=="template_fallback" for c in qwen.checks))


def run():
    raw = PDF.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==SHA
    # Separate process-local gateway and CPU instance of the same pinned neural checkpoint.
    # The only external connection is the local model invoked by the experimental route.
    app = create_app(experimental=lambda:ExperimentalExtractor(dict(SETTINGS,device="cpu")))
    with TestClient(app) as client:
        times = {}
        def call(path,**kwargs):
            start = perf_counter()
            res = client.post(path,**kwargs) if kwargs else client.get(path)
            res.raise_for_status()
            times[path.split("/")[-1]] = round(perf_counter()-start,3)
            return res.json()["data"]
        report = call("/v1/documents",files={"file":(PDF.name,raw,"application/pdf")},
                      data={"source_id":"DEMO-EN-021-SIMULATION","language":"en",
                            "mode":"experimental","fact_review":"true"})
        token = report["review_id"]
        route = "/v1/fact-reviews/"+token
        initial = call(route)
        rows = audit(initial)
        accepted = call("/v1/verified-facts/"+token)
        assert not accepted["facts"]
        pending = [f for f in initial["candidates"] if f["fact_id"] not in BLOCKED]
        # Approve symptom parents before their attributes, using public decisions only.
        pending.sort(key=lambda f:bool(f["symptom_id"]))
        for current in pending:
            payload = dict(revision=accepted["revision"],fact_id=current["fact_id"],
                           action="verified",source_checked=True)
            if current["measurement"]:
                payload["checked_fields"] = sorted(LAB_FIELDS)
            reviewed = call(route+"/decisions",json=payload)
            previous = {x["fact_id"] for x in accepted["facts"]}
            accepted = call("/v1/verified-facts/"+token)
            assert {x["fact_id"] for x in accepted["facts"]}==previous|{current["fact_id"]}
        assert len(accepted["facts"])==24 and len(reviewed["history"])==24
        snapshot = VerifiedFacts.model_validate(accepted)
        req = dict(revision=snapshot.revision)
        info = Understanding.model_validate(call(route+"/understanding",json=req))
        base = VideoPlan.model_validate(call(route+"/video-plan",json=req))
        qwen = ExplanationResult.model_validate(call(route+"/experimental-explanations",
                                                   json=dict(**req,mode="constrained")))
        stats = check_outputs(snapshot,info,base,qwen)
        print("Verified",len(snapshot.facts),"scenes",len(base.scenes),stats,flush=True)
        print("Inference seconds",times["experimental-explanations"],flush=True)
    # No live capability tokens in the exported, fictional results.
    export = dict(sample="DEMO-EN-021",fictional=True,simulated_review=True,human_review=False,
                  clinical_validation=False,sha256=SHA,candidate_audit=rows,review=reviewed,
                  verified_facts=accepted,understanding=info.model_dump(),template_plan=base.model_dump(),
                  qwen_constrained=qwen.model_dump(),comparison=stats,
                  latency_seconds={k:times[k] for k in ("documents","understanding","video-plan","experimental-explanations")})
    DEST.parent.mkdir(parents=True,exist_ok=True)
    DEST.write_text(json.dumps(export,ensure_ascii=False,indent=2).replace(token,"isolated-fictional-test"),encoding="utf8")


if __name__=="__main__":
    run()
