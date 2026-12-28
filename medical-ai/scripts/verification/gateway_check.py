"""Known-case regression checks only. Never write the sealed evaluation or earlier audit files."""
import hashlib
import json
from pathlib import Path

import httpx

from medstory.gateway import LAB_FIELDS

ROOT = Path("data/extraction_verification")
OLD = Path("docs/audit/extraction_verification")
OUT = Path("docs/audit/verified_facts")
REFERENCE = "ed061b0182c910578c3a833c710c48f04588c96150fdd1776cd7d5402999849e"


def save(name,data):
    (OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")


def run():
    reference = (ROOT/"expected.json").read_bytes()
    assert hashlib.sha256(reference).hexdigest()==REFERENCE
    records = {r["id"]:r for r in json.loads(reference)["records"]}
    OUT.mkdir(exist_ok=True)
    with httpx.Client(base_url="http://127.0.0.1:8012",trust_env=False,timeout=60) as c:
        def call(path,**args):
            response = c.post(path,**args) if args else c.get(path)
            response.raise_for_status()
            return response.json()["data"]
        health = call("/health")
        assert health["model_status"]=="experimental" and health["epoch"]==4
        results = {}
        for name in ("verify-04","verify-07","verify-12"):
            source = (ROOT/(name+".pdf")).read_bytes()
            assert hashlib.sha256(source).hexdigest()==records[name]["sha256"]
            original = json.loads((OLD/(name+".json")).read_bytes())["data"]["pages"][0]
            new = call("/v1/documents",files={"file":(name+".pdf",source,"application/pdf")},
                       data={"source_id":name,"mode":"experimental","language":records[name]["language"],
                             "fact_review":"true"})
            page, = new["pages"]
            path = "/v1/fact-reviews/"+new["review_id"]
            verified = "/v1/verified-facts/"+new["review_id"]
            assert not call(verified)["facts"]
            if name=="verify-04":
                assert original["condition_mentions"][0]["assertion"]=="unknown"
                assert page["condition_mentions"][0]["assertion"]=="historical"
                results[name] = {"before":"unknown","after":"historical"}
            if name=="verify-07":
                before = [(x["text"],x["assertion"]) for x in original["mentions"] if x["label"]=="symptom_type"]
                after = [(x["text"],x["assertion"]) for x in page["mentions"] if x["label"]=="symptom_type"]
                assert ("Denies","documented") in before and ("nausea","negated") in after
                assert all(x[0]!="Denies" for x in after)
                results[name] = {"before":before,"after":after}
            if name=="verify-12":
                review = call(path)
                lab = next(f for f in review["candidates"] if f["measurement"] and f["measurement"]["name"]=="البوتاسيوم")
                assert lab["measurement"]["value"]=="٤٤" and "numeric_disagreement" in lab["issues"]
                proposal = dict(revision=0,fact_id=lab["fact_id"],action="verified",source_checked=True)
                bad = c.post(path+"/decisions",json=proposal)
                assert bad.status_code==422 and not call(verified)["facts"]
                # Explicit fictional test decision based on the source image, never an OCR substitution.
                proposal.update(action="corrected",checked_fields=sorted(LAB_FIELDS),
                                correction=dict(value="٤٫٤",unit="mmol/L",reference_interval=None))
                audit = call(path+"/decisions",json=proposal)
                assert audit["report"]["pages"][0]["ocr_evidence"]==page["ocr_evidence"]
                assert audit["history"][0]["before"]["measurement"]["value"]=="٤٤"
                payload = call(verified)
                only, = payload["facts"]
                assert only["measurement"]["value"]=="٤٫٤" and only["state"]=="corrected"
                scene = call(path+"/video-script",json=dict(language="ar",revision=1))
                assert [s["narration"] for s in scene["scenes"]]==["البوتاسيوم ٤٫٤ mmol/L"]
                # The capability token is only useful in the running process. Do not archive it.
                for obj in (payload,scene,audit,audit["report"]):
                    obj["review_id"]="fictional-example"
                save("verified-facts.json",payload)
                save("review-history.json",audit)
                save("verified-script.json",scene)
                results[name] = dict(raw="٤٤",decision="corrected",approved="٤٫٤",
                                     missing_field_checks_code=bad.status_code,accepted_count=1)
    save("known-failures.json",dict(reference_sha256=REFERENCE,health=health,results=results))
    print(results)


if __name__=="__main__":
    run()
