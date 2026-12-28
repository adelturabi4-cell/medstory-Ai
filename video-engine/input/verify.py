"""Offline integrity and contract checks for the fictional integration package."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parent

def load(path):
    return json.loads(path.read_text("utf8"))

def verify():
    manifest={name:digest for digest,name in (line.split("  ",1) for line in
        (ROOT/"SHA256SUMS").read_text("utf8").splitlines())}
    paths={p.relative_to(ROOT).as_posix():p for p in ROOT.rglob("*") if p.is_file() and p.name!="SHA256SUMS"}
    if paths.keys()!=manifest.keys():raise ValueError("Bundle membership mismatch")
    for name,path in paths.items():
        if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest[name]:raise ValueError(name)
        if path.suffix==".json":load(path)
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        validators={}
    else:
        validators={f.stem:Draft202012Validator(load(f)) for f in (ROOT/"schemas").glob("*.json")}
    spec=load(ROOT/"openapi.json")
    for example in load(ROOT/"examples/workflow.json"):
        route=example["path"].replace("fictional-primary","{review_id}")
        operation=spec["paths"][route][example["method"].lower()]
        if validators:
            response=operation["responses"][str(example["status"])]["content"]["application/json"]["schema"]
            Draft202012Validator({**response,"components":spec["components"]}).validate(example["response"])
            if example["request"] is not None:
                schema=operation["requestBody"]["content"]["application/json"]["schema"]
                Draft202012Validator({**schema,"components":spec["components"]}).validate(example["request"])
    count=0
    for folder in sorted((ROOT/"fixtures").iterdir()):
        plan=load(folder/"video_plan.json")
        facts=load(folder/"verified_facts.json")
        source=load(folder/"source.json")
        if source["sha256"]!=hashlib.sha256((folder/"report.pdf").read_bytes()).hexdigest():
            raise ValueError("PDF hash mismatch")
        if plan["revision"]!=facts["revision"] or plan["revision"]!=source["source_review"]["revision"]+1:
            raise ValueError("Stale fixture")
        if validators:
            validators["VideoPlan"].validate(plan)
            validators["VerifiedFacts"].validate(facts)
        lookup={f["fact_id"]:f for f in facts["facts"]}
        seen=set()
        evidence=set()
        for scene in plan["scenes"]:
            count+=1
            if validators:validators["Scene"].validate(scene)
            evidence.update(scene["medical_evidence_ids"])
            for fid,ref in zip(scene["patient_fact_ids"],scene["source_references"],strict=True):
                seen.add(fid)
                fact=lookup[fid]
                page=source["pages"][ref["page"]-1]["text"]
                text=page[ref["start"]:ref["end"]]
                if ref!=fact["source"] or ref["document_sha256"]!=source["sha256"] or not text:
                    raise ValueError("Invalid source reference")
                if fact["text"] is not None and text!=fact["text"]:raise ValueError("Quote mismatch")
                if fact["measurement"] and fact["measurement"]["name"] not in text:raise ValueError("Lab mismatch")
        if seen!=lookup.keys() or evidence!={x["id"] for x in plan["evidence"]}:
            raise ValueError("Coverage mismatch")
    print(len(paths),"files verified,",count,"scenes,", "JSON Schema checked" if validators else "optional JSON Schema checks skipped")

if __name__=="__main__":
    verify()
