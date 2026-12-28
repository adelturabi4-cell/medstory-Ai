"""Export verified fictional fixtures from an isolated app, never from a live review."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile,ZIP_DEFLATED

import httpx
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from medstory.api import create_app
from medstory.experimental import ExperimentalExtractor, SETTINGS
from medstory.gateway import LAB_FIELDS, VerifiedFacts
from medstory.planning import Scene, VideoPlan, TARGETS, SYMBOLS
from scripts.verification.acceptance import PDF, SHA, audit, BLOCKED
from scripts.verification.final_run import ROOT, load, review
from scripts.verification.final_freeze import sha

DEST=Path("docs/integration_mvp")
ZIP=DEST.with_suffix(".zip")
BASE="http://127.0.0.1:8012"

def save(name,data):
    path=DEST/name
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n","utf8")

def read(path):
    return json.loads(path.read_text("utf8"))

def schemas():
    for cls in (Scene,VideoPlan,VerifiedFacts):
        schema=cls.model_json_schema()
        schema["$schema"]="https://json-schema.org/draft/2020-12/schema"
        Draft202012Validator.check_schema(schema)
        save("schemas/"+cls.__name__+".json",schema)

def fixture(client,name,path,source,case=None):
    raw=path.read_bytes()
    assert sha(path)==(case["sha256"] if case else SHA)
    doc=client.post("/v1/documents",files={"file":(path.name,raw,"application/pdf")},
                    data={"mode":"experimental","language":"en","source_id":source,"fact_review":"true"})
    doc.raise_for_status()
    token=doc.json()["data"]["review_id"]
    url="/v1/fact-reviews/"+token
    examples=[]
    def call(route,payload=None,status=200):
        res=client.get(route) if payload is None else client.post(route,json=payload)
        assert res.status_code==status,(route,res.text[:300])
        if not case:
            examples.append(dict(method=res.request.method,path=route,request=payload,status=status,response=res.json()))
        return res.json()["data"]
    before=call(url)
    if case:
        snapshot,decisions,skipped=review(client,case,before,url)
        assert all(item["reason"].startswith("gateway block:") for item in skipped)
        assert len(snapshot.facts)==len(case["labs"])+len([e for e in case["entities"] if e["assertion"]!="uncertain"])
    else:
        audit(before)
        decisions=[]
        for fact in sorted(before["candidates"],key=lambda c:bool(c["symptom_id"])):
            if fact["fact_id"] in BLOCKED: continue
            payload=dict(revision=len(decisions),fact_id=fact["fact_id"],action="verified",source_checked=True)
            if fact["measurement"]:payload["checked_fields"]=sorted(LAB_FIELDS)
            decisions.append(payload)
            response=call(url+"/decisions",payload)
            if len(decisions)>1:examples.pop()
    rev=len(decisions)
    call(url+"/publication",dict(revision=rev),422)
    pending=call(url)
    assert not pending["source_reviewed"]
    for item in pending["candidates"]:
        if item["state"] in ("verified","corrected"):continue
        assert item["blocked"]
        payload=dict(revision=rev,fact_id=item["fact_id"],action="rejected",source_checked=True)
        call(url+"/decisions",payload)
        decisions.append(payload)
        rev+=1
        if not case and item["fact_id"]!="f16":examples.pop()
    pages=[dict(page=p["page"],text=p["text"]) for p in before["report"]["pages"]]
    if case:assert " ".join(pages[0]["text"].split())==" ".join(case["source"].split())
    source_review=dict(revision=rev,source_checked=True,complete=True,pages=pages)
    reviewed=call(url+"/source-review",source_review)
    assert reviewed["source_reviewed"] and reviewed["revision"]==rev+1
    rev+=1
    call(url+"/story",dict(revision=rev-1),409)
    verified=call("/v1/verified-facts/"+token)
    summary=call(url+"/understanding",dict(revision=rev))
    draft=call(url+"/story",dict(revision=rev))
    publication=call(url+"/publication",dict(revision=rev))
    assert draft==publication and publication["strategy"]=="template"
    if not case:
        assert len(verified["facts"])==24
        assert publication==read(Path("docs/audit/story/DEMO-EN-021.json"))["after"] | {"revision":rev}
    def clean(obj):
        return json.loads(json.dumps(obj,ensure_ascii=False).replace(token,"fictional-"+name))
    folder="fixtures/"+name+"/"
    save(folder+"video_plan.json",publication)
    save(folder+"verified_facts.json",clean(verified))
    save(folder+"understanding.json",summary)
    save(folder+"source.json",dict(fictional=True,simulated_review=True,clinical_validation=False,
        source_id=source,sha256=sha(path),pages=pages,source_review=source_review,decisions=decisions))
    shutil.copyfile(path,DEST/folder/"report.pdf")
    if not case:
        save("examples/upload.json",clean(dict(method="POST",path="/v1/documents",content_type="multipart/form-data",
            fields=dict(source_id=source,mode="experimental",language="en",fact_review="true"),file="fixtures/primary/report.pdf",
            response=doc.json())))
        save("examples/workflow.json",clean(examples))
    print(name,len(verified["facts"]),len(publication["scenes"]),sum(x["duration_seconds"] for x in publication["scenes"]),flush=True)

def build():
    DEST.mkdir(exist_ok=False)
    with httpx.Client(trust_env=False,timeout=10) as c:
        spec=c.get(BASE+"/openapi.json").json()
        assert spec==read(Path("docs/openapi.json"))
        save("openapi.json",spec)
        save("examples/health.json",c.get(BASE+"/health").json())
        save("examples/conditions.json",c.get(BASE+"/v1/conditions").json())
        assert c.get("http://127.0.0.1:8013/health").status_code==200
    schemas()
    save("anatomy.json",dict(kind="semantic_targets",mesh_ids=None,conditions=TARGETS,laboratory_evidence=SYMBOLS))
    ref=load()
    app=create_app(experimental=lambda:ExperimentalExtractor(dict(SETTINGS,device="cpu")))
    assert app.openapi()==spec
    with TestClient(app) as c:
        fixture(c,"primary",PDF,"DEMO-EN-021-SIMULATION")
        for name,i in (("myocardial_infarction",3),("ischemic_stroke",4)):
            case=ref["records"][i-1]
            fixture(c,name,ROOT/"reports"/(case["id"]+".pdf"),case["id"],case)
    for name in ("RELIABILITY_REPORT.md",):
        shutil.copyfile(Path("docs")/name,DEST/name)
    freeze={str(p):sha(p) for folder in ("medstory","configs","tests","runs","assets","data","docs/audit")
            for p in sorted(Path(folder).rglob("*")) if p.is_file() and "__pycache__" not in p.parts and p.suffix!=".pyc"}
    for name in ("requirements.txt","data.schema.json","docs/openapi.json"):
        freeze[name]=sha(Path(name))
    save("engine-lock.json",dict(checkpoint=SETTINGS["checkpoint"],checkpoint_sha256=SETTINGS["sha256"],
         files=freeze,scope="Local project fingerprints only. No model weights or training sets included."))
    print("Locked",len(freeze),"files")

def verify():
    for path in DEST.rglob("*.json"):read(path)
    spec=read(DEST/"openapi.json")
    assert spec==read(Path("docs/openapi.json"))
    for folder in (DEST/"fixtures").iterdir():
        plan=read(folder/"video_plan.json")
        source=read(folder/"source.json")
        facts=read(folder/"verified_facts.json")
        assert sha(folder/"report.pdf")==source["sha256"]
        assert plan["revision"]==facts["revision"]==source["source_review"]["revision"]+1
        for cls,obj in [(VideoPlan,plan),(VerifiedFacts,facts),*((Scene,s) for s in plan["scenes"])]:
            Draft202012Validator(read(DEST/"schemas"/(cls.__name__+".json"))).validate(obj)
            cls.model_validate(obj)
        by_id={x["fact_id"]:x for x in facts["facts"]}
        assert set(by_id)=={k for s in plan["scenes"] for k in s["patient_fact_ids"]}
        assert {x["id"] for x in plan["evidence"]}=={k for s in plan["scenes"] for k in s["medical_evidence_ids"]}
        for s in plan["scenes"]:
            assert s["narration_ar"] and s["narration_en"]
            for key,ref in zip(s["patient_fact_ids"],s["source_references"],strict=True):
                assert ref==by_id[key]["source"] and ref["document_sha256"]==source["sha256"]
                text=source["pages"][ref["page"]-1]["text"][ref["start"]:ref["end"]]
                assert text and (by_id[key]["text"]==text or by_id[key]["measurement"]["name"] in text)
    for item in read(DEST/"examples/workflow.json"):
        assert item["path"].replace("fictional-primary","{review_id}") in spec["paths"]
    for k,h in read(DEST/"engine-lock.json")["files"].items():
        assert sha(Path(k))==h,k
    print("Verified schemas, fixtures, source anchors, endpoint paths and engine fingerprints")

def package():
    verify()
    assert (DEST/"README.md").is_file()
    paths=sorted(p for p in DEST.rglob("*") if p.is_file() and p.name!="SHA256SUMS")
    checks={p.relative_to(DEST).as_posix():sha(p) for p in paths}
    (DEST/"SHA256SUMS").write_text("".join(f"{h}  {k}\n" for k,h in checks.items()),"utf8")
    with ZipFile(ZIP,"w",ZIP_DEFLATED) as z:
        for p in paths+[DEST/"SHA256SUMS"]:z.write(p,p.relative_to(DEST).as_posix())
    with ZipFile(ZIP) as z:
        assert z.testzip() is None and len(z.namelist())==len(checks)+1
        for name,h in checks.items():assert hashlib.sha256(z.read(name)).hexdigest()==h
    print("ZIP",len(checks)+1,"files",sha(ZIP))

if __name__=="__main__":
    {"build":build,"verify":verify,"package":package}[sys.argv[1]]()
