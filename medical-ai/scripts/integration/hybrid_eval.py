"""Run from the repository root with python -m scripts.integration.hybrid_eval."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import httpx

from medstory.data import Corpus, tokenizer_for
from medstory.schema import Config, LABELS, Record, save_json

ROOT = Path("data/integration")
OUT = Path("docs/audit")
BASE = "http://127.0.0.1:8012"


def load(path):
    return json.loads(path.read_bytes())


def post(client, path, **args):
    response = client.post("/v1/"+path, **args)
    response.raise_for_status()
    return response.json()


def scores(gold, found):
    def row(g, f):
        n = sum((g & f).values())
        a, b = sum(g.values()), sum(f.values())
        return dict(tp=n, gold=a, predicted=b, precision=n/b if b else None,
                    recall=n/a if a else None, f1=2*n/(a+b) if a+b else None)
    return {"micro":row(gold, found), **{
        l:row(Counter({k:v for k,v in gold.items() if k[0]==l}),
              Counter({k:v for k,v in found.items() if k[0]==l})) for l in LABELS}}


def entities(pages):
    found = Counter()
    for page in pages:
        for m in page["mentions"]:
            assert page["text"][m["start"]:m["end"]]==m["text"]
            found[m["label"],m["text"]]+=1
    return found


def sample(client):
    file = ROOT/"MedStory-Sample-Report.pdf"
    result = {}
    for key,ocr in (("native",False),("ocr",True)):
        response = post(client,"documents",files={"file":(file.name,file.read_bytes(),"application/pdf")},
                        data=dict(mode="experimental",language="en",source_id="sample",force_ocr=str(ocr)))
        save_json(OUT/("sample-after.json" if not ocr else "sample-ocr.json"), response)
        p = response["data"]["pages"][0]
        result[key] = dict(labs=[{k:r[k] for k in ("name","value","unit","reference_interval","comparison")}
                                 for r in p["laboratory"]],mentions=[(m["label"],m["text"],m["assertion"])
                                 for m in p["mentions"]],relations=[{k:o[k]["text"] if o[k] else None
                                 for k in ("symptom","location","duration","severity","pain_score","spread")}
                                 for o in p["clinical_observations"]])
    reviewed = dict(source_id="sample",page=1,source_kind="document",confirmed=True,corrections=[],
                    text=load(OUT/"sample-after.json")["data"]["pages"][0]["text"])
    scene = post(client,"video-script",json=dict(language="en",sources=[reviewed]))["data"]["scenes"][0]
    assert scene["source"]["quote"]==reviewed["text"]
    save_json(OUT/"sample-script.json",scene)
    assert {d["condition_id"] for d in scene["educational_definitions"]}=={"t2d","ckd"}
    assert all(row["value"] in scene["source"]["quote"] for row in result["native"]["labs"])
    assert scene["visual"]=="source_card"
    corrected = dict(source_id="sample",page=1,source_kind="document",
                     text=reviewed["text"].replace("155","151"))
    revised = post(client,"transcription",json=dict(sources=[corrected]))["data"]["pages"][0]
    assert revised["laboratory"][1]["value"]=="151"
    edited = dict(**corrected,confirmed=True,corrections=[
        dict(start=210,text="Type 2 diabetes mellitus",label="condition",assertion="historical")])
    scene = post(client,"video-script",json=dict(language="en",sources=[edited]))["data"]["scenes"][0]
    assert "151" in scene["narration"] and "155" not in scene["narration"]
    assert [d["condition_id"] for d in scene["educational_definitions"]]==["ckd"]
    save_json(OUT/"sample-corrected-script.json",scene)
    return result


def run():
    refs = load(ROOT/"reference.json")
    records = [Record.model_validate(r["record"]) for r in refs]
    folder = Path("runs/weak-02/best")
    tokenizer = tokenizer_for(str(folder))
    cfg = Config.model_validate(load(folder/"experiment.json")["config"])
    corpus = Corpus(records,tokenizer,cfg)
    results, errors = {}, []
    with httpx.Client(base_url=BASE,timeout=90,trust_env=False) as client:
        for lang in ("en","ar"):
            gold, found = Counter(), {k:Counter() for k in ("before_text","before_pdf","after_text","after_pdf")}
            stats = Counter()
            ocr_errors = []
            for i,r in enumerate(records):
                if r.language!=lang:
                    continue
                file = ROOT/"reports"/(r.id+".pdf")
                assert hashlib.sha256(file.read_bytes()).hexdigest()==refs[i]["pdf_sha256"]
                before = load(ROOT/"results"/(r.id+".json"))
                after = post(client,"symptoms",json=dict(text=r.text,source_id=r.id,mode="experimental"))
                doc = post(client,"documents",data=dict(mode="experimental",source_id=r.id,language=lang),
                           files={"file":(file.name,file.read_bytes(),"application/pdf")})
                if lang=="ar":
                    for key,pages in (("before",before["document"]["data"]["pages"]),
                                      ("after",doc["data"]["pages"])):
                        source = " ".join(r.text.split())
                        observed = " ".join(" ".join(p["text"] for p in pages).split())
                        ocr_errors.append(dict(id=r.id,run=key,expected=source,observed=observed,
                                               missing_lines=[line for line in r.text.splitlines()
                                                              if line not in observed]))
                expected = Counter((m.label,m.text) for m in r.spans)
                gold.update(expected)
                for key,pages in zip(found,([before["direct"]["data"]],before["document"]["data"]["pages"],
                                             [after["data"]],doc["data"]["pages"])):
                    counts = entities(pages)
                    found[key].update(counts)
                    errors.append(dict(id=r.id,run=key,missed=list((expected-counts).elements()),
                                       extra=list((counts-expected).elements())))
                tokens = tokenizer.tokenize(r.text)
                stats.update(dict(tokens=len(tokens),words=len(re.findall(r"\w+",r.text)),
                                  continuation=sum(t.startswith("##") for t in tokens),
                                  unknown=tokens.count(tokenizer.unk_token),spans=len(r.spans),
                                  aligned=len(r.spans),records=1))
                assert len(tokens)==len(corpus.offsets[i])
            results[lang] = dict(tokenizer=stats,ocr_errors=ocr_errors,metrics={k:scores(gold,v) for k,v in found.items()})
        results["sample"] = sample(client)
        review = [Record.model_validate(r) for r in load(Path("data/review/bilingual.json"))["records"]]
        Corpus(review,tokenizer,cfg)
        assert not {r.text for r in review} & {r.text for r in records}
        results["review_pack"] = {}
        for lang in ("ar","en","mixed"):
            gold,found = Counter(),Counter()
            for r in review:
                if r.language!=lang:
                    continue
                page = post(client,"symptoms",json=dict(text=r.text,source_id=r.id,mode="experimental"))["data"]
                expected = Counter((m.label,m.text) for m in r.spans)
                observed = entities([page])
                gold.update(expected)
                found.update(observed)
                errors.append(dict(id=r.id,run="review_pack",missed=list((expected-observed).elements()),
                                   extra=list((observed-expected).elements())))
            results["review_pack"][lang] = scores(gold,found)
    save_json(OUT/"hybrid-evaluation.json",dict(results=results,errors=errors))
    for lang in ("ar","en"):
        print(lang,results[lang]["tokenizer"])
        for key,metric in results[lang]["metrics"].items():
            print(key,metric["micro"])


if __name__=="__main__":
    run()
