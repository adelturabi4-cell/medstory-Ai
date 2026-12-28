"""Run only against isolated, fictional FastAPI sessions. No live review decisions."""
from collections import Counter
from datetime import datetime, timezone
import json
import re
from time import perf_counter
import unicodedata

from fastapi.testclient import TestClient
from medstory.api import create_app
from medstory.clinical import structured
from medstory.experimental import SETTINGS, ExperimentalExtractor
from medstory.gateway import LAB_FIELDS, VerifiedFacts
from medstory.explanations import ExplanationResult, validate_explanation
from medstory.planning import VideoPlan, Understanding, validate
from .final_freeze import ROOT,sha
from .evaluate import scores

SEAL = "e0e2c9ed05b5fed0ac84731feedf66063ce7a041bede0e6bc63337895031f323"
FIELDS = ("name","value","unit","reference_interval")

def load():
    path=ROOT/"expected.json"
    if sha(path)!=SEAL or (ROOT/"expected.sha256").read_text()!=SEAL:
        raise ValueError("Reference hash changed")
    data=json.loads(path.read_text("utf8"))
    for row in data["records"]:
        if sha(ROOT/"reports"/(row["id"]+".pdf"))!=row["sha256"]:
            raise ValueError("PDF changed")
    return data

def norm(text):
    return " ".join(unicodedata.normalize("NFC",text).split())

def distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        line=[i]
        for j,y in enumerate(b,1):
            line.append(min(prev[j]+1,line[-1]+1,prev[j-1]+(x!=y)))
        prev=line
    return prev[-1]

def key(f):
    return (f["label"],norm(f["text"]),f.get("condition_id"))

def compare(record,page):
    actual=page["mentions"]
    expected=record["entities"]
    remaining=list(actual)
    pairs=[]
    missing=[]
    for target in expected:
        found=next((x for x in remaining if key(x)==key(target)),None)
        if found:
            remaining.remove(found)
            pairs.append((target,found))
        else:
            missing.append(target)
    counts={}
    for kind in ("all","condition","symptom_type","body_region","location","duration","pain_severity","spread"):
        keep=lambda x: kind=="all" or x["label"]==kind
        gold=[x for x in expected if keep(x)]
        pred=[x for x in actual if keep(x)]
        matched=[(x,y) for x,y in pairs if keep(x)]
        counts[kind]=scores([len(matched),len(gold),len(pred)])
        counts[kind]["assertions_correct"]=sum(x["assertion"]==y["assertion"] for x,y in matched)
        counts[kind]["exact_set"]=len(gold)==len(pred)==counts[kind]["assertions_correct"]
    labs=page["laboratory"]
    extra=list(labs)
    rows=[]
    for expected_lab in record["labs"]:
        found=next((x for x in extra if x["name"]==expected_lab["name"]),None)
        if found: extra.remove(found)
        checks={k:bool(found and found[k]==expected_lab[k]) for k in FIELDS}
        checks["exact"]=all(checks.values()) and not found.get("qualifier") and not found.get("flag")
        rows.append(dict(expected=expected_lab,actual=found,checks=checks))
    return dict(counts=counts,missing=missing,unexpected=remaining,
                assertion_errors=[dict(expected=x,actual=y) for x,y in pairs if x["assertion"]!=y["assertion"]],
                labs=rows,extra_labs=extra)

def review(client,record,initial,route):
    candidates=initial["candidates"]
    lookup={x["fact_id"]:x for x in candidates}
    accepted=set()
    decisions=[]
    skipped=[]
    remaining=list(record["entities"])+list(record["extra"])
    labs=list(record["labs"])
    for fact in sorted(candidates,key=lambda f:bool(f["symptom_id"])):
        fid=fact["fact_id"]
        lab=fact["measurement"]
        reason=None
        if fact["blocked"]: reason="gateway block: "+", ".join(fact["blocked"])
        elif lab:
            match=next((x for x in labs if all(x[k]==lab[k] for k in FIELDS)),None)
            if not match or any(lab[k] for k in ("qualifier","flag","reference_unit")):
                reason="lab mismatch"
        else:
            match=next((x for x in remaining if key(x)==key(fact)),None)
            parent=lookup.get(fact["symptom_id"])
            if not match or match.get("assertion")!=fact["assertion"]:
                reason="unmatched span or assertion"
            elif match.get("parent")!=(parent["text"] if parent else None) or (parent and parent["fact_id"] not in accepted):
                reason="unsupported link"
            elif match.get("assertion")=="uncertain":
                reason="uncertain"
        if not reason:
            payload=dict(revision=len(accepted),fact_id=fid,action="verified",source_checked=True)
            if lab:
                payload["checked_fields"]=sorted(LAB_FIELDS)
                if "possible_missing_decimal" in fact["issues"]: payload["decimal_checked"]=True
            res=client.post(route+"/decisions",json=payload)
            if res.status_code==200:
                accepted.add(fid)
                (labs if lab else remaining).remove(match)
                decisions.append(payload)
            else:
                reason="gateway refused: "+str(res.json().get("error"))
        if reason: skipped.append(dict(fact_id=fid,reason=reason))
    res=client.get("/v1/verified-facts/"+initial["review_id"])
    res.raise_for_status()
    snapshot=VerifiedFacts.model_validate(res.json()["data"])
    assert set(f.fact_id for f in snapshot.facts)==accepted
    return snapshot,decisions,skipped

def audit(plan,snapshot,record,targets):
    facts={f.fact_id:f for f in snapshot.facts}
    covered=set()
    issues=[]
    expected_evidence=set()
    for f in facts.values():
        if f.condition_id and f.assertion=="documented":
            expected_evidence.update(f.condition_id+"."+s for s in ("function","definition","mechanism"))
        if f.measurement:
            expected_evidence.add("lab."+next(x["card"] for x in record["labs"] if x["name"]==f.measurement.name))
    seen=set()
    for row in plan.scenes:
        covered.update(row.patient_fact_ids)
        seen.update(row.medical_evidence_ids)
        if row.source_references!=[facts[x].source for x in row.patient_fact_ids]:
            issues.append(row.scene_id+" source mismatch")
        expected_targets=set()
        for eid in row.medical_evidence_ids:
            expected_targets.update(targets[eid.split(".")[1] if eid.startswith("lab.") else eid.split(".")[0]])
        if set(row.anatomical_targets)!=expected_targets:
            issues.append(row.scene_id+" target mismatch")
        for fid in row.patient_fact_ids:
            f=facts[fid]
            if f.assertion=="negated" and row.scene_type!="negation" or f.assertion=="historical" and row.scene_type!="history":
                issues.append(row.scene_id+" assertion mismatch "+fid)
            if f.measurement:
                lab=f.measurement
                for lang in ("en","ar"):
                    speech=getattr(row,"narration_"+lang)
                    if any(v not in speech for v in [lab.value,*(lab.reference_interval or [])]):
                        issues.append(row.scene_id+" missing numeric text "+lang)
                    if lab.value+" "+lab.unit not in getattr(row.on_screen_text,lang):
                        issues.append(row.scene_id+" display mismatch "+lang)
    return dict(covered=sorted(covered),missing_ids=sorted(set(facts)-covered),
                missing_evidence=sorted(expected_evidence-seen),extra_evidence=sorted(seen-expected_evidence),
                issues=issues,scenes=len(plan.scenes),seconds=sum(x.duration_seconds for x in plan.scenes))

def run(client,record,targets,*,report_dir=None):
    uid=record["id"]
    start=perf_counter()
    times={}
    def post(path,**kwargs):
        t=perf_counter()
        res=client.post(path,**kwargs)
        times[path.split("/")[-1]]=round(perf_counter()-t,3)
        res.raise_for_status()
        return res.json()["data"]
    pdf=(report_dir or ROOT/"reports")/(uid+".pdf")
    data=post("/v1/documents",files={"file":(pdf.name,pdf.read_bytes(),"application/pdf")},
              data={"mode":"experimental","source_id":uid,"language":"mixed" if record["lang"]=="ar" else "en",
                    "fact_review":"true"})
    token=data["review_id"]
    route="/v1/fact-reviews/"+token
    page,=data["pages"]
    actual=compare(record,page)
    t=perf_counter()
    raw=record["source"]
    clean=structured(raw,client.app.state.extractor.extract(raw),1,"transcription")
    control=compare(record,clean)
    times["clean_control"]=round(perf_counter()-t,3)
    a,b=norm(raw),norm(page["text"])
    errors=dict(method=page["method"],char_edits=distance(a,b),chars=len(a),
                word_edits=distance(a.split(),b.split()),words=len(a.split()),
                missing_lines=[x for x in raw.splitlines() if norm(x) not in b])
    t=perf_counter()
    initial=client.get(route).json()["data"]
    snapshot,decisions,skipped=review(client,record,initial,route)
    times["review"]=round(perf_counter()-t,3)
    result=dict(id=uid,expected=record,page=page,events=data["events"],clean_mentions=clean["mentions"],
                clean_labs=clean["laboratory"],control=control,extraction=actual,text_errors=errors,
                candidates=initial["candidates"],decisions=decisions,skipped=skipped,verified=snapshot.model_dump(),
                times=times,plans={},checks={},failures={})
    req=dict(revision=snapshot.revision)
    for mode,path in [("understanding","understanding"),("template","story"),("qwen","experimental-explanations")]:
        try:
            obj=post(route+"/"+path,json={**req,"mode":"constrained"} if mode=="qwen" else req)
            if mode=="understanding":
                info=Understanding.model_validate(obj)
                result[mode]=obj
                continue
            if mode=="qwen":
                qwen=ExplanationResult.model_validate(obj)
                validate_explanation(qwen,snapshot)
                video=qwen.video_plan
                result["qwen_checks"]=obj["checks"]
            else:
                video=VideoPlan.model_validate(obj)
                base=VideoPlan.model_validate(post(route+"/video-plan",json=req))
                if report_dir is None:
                    validate(base,info)
                else:
                    from medstory.planning import anchored_plan, PlanningRequest
                    assert base==anchored_plan(snapshot,PlanningRequest(**req))
            result["plans"][mode]=video.model_dump()
            result["checks"][mode]=audit(video,snapshot,record,targets)
        except Exception as exc:
            result["failures"][mode]=str(exc)
    if report_dir is not None:
        result["publication_without_review"]=client.post(route+"/publication",json=req).status_code
        assert result["publication_without_review"]==422
    times["total"]=round(perf_counter()-start,3)
    return json.loads(json.dumps(result,ensure_ascii=False).replace(token,"isolated-"+uid))

def main():
    ref=load()
    out=ROOT/"video_plans"
    out.mkdir(exist_ok=True)
    started=perf_counter()
    app=create_app(experimental=lambda:ExperimentalExtractor(dict(SETTINGS,device="cpu")))
    with TestClient(app) as client:
        results=dict(seal=SEAL,criteria=ref["criteria"],fictional=True,clinical_review=False,simulated_review=True,
                     checkpoint=SETTINGS["checkpoint"],sha256=SETTINGS["sha256"],device="cpu",
                     started=datetime.now(timezone.utc).isoformat(),reports=[])
        for record in ref["records"]:
            uid=record["id"]
            print("Running",uid,flush=True)
            try:
                row=run(client,record,ref["targets"])
            except Exception as exc:
                import traceback
                traceback.print_exc()
                row=dict(id=uid,expected=record,failures={"pipeline":str(exc)})
            for mode,video in row.get("plans",{}).items():
                (out/f"{uid}-{mode}.json").write_text(json.dumps(video,ensure_ascii=False,indent=2),"utf8")
            results["reports"].append(row)
            results["elapsed"]=round(perf_counter()-started,3)
            (ROOT/"results.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),"utf8")
            print(uid,row.get("times"),row.get("failures"),flush=True)
    load()

if __name__=="__main__":
    main()
