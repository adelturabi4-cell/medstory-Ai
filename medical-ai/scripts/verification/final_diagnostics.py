"""Separate checkpoint-only audit of frozen inputs, independent of the hybrid service."""
import json
from types import SimpleNamespace
from time import perf_counter

from medstory.data import Corpus
from medstory.engine import predict_corpus
from medstory.experimental import ExperimentalExtractor, SETTINGS
from medstory.schema import LABELS
from .final_run import ROOT, load, key, scores

def score(record,spans):
    expected=[x for x in record["entities"] if x["label"] in LABELS]
    gold=[(x["label"],x["text"]) for x in expected]
    hits=0
    for item in spans:
        pair=(item["label"],item["text"])
        if pair in gold:
            hits+=1
            gold.remove(pair)
    return scores([hits,len(expected),len(spans)])

def main():
    start=perf_counter()
    ref=load()
    rows=json.loads((ROOT/"results.json").read_text("utf8"))["reports"]
    assert len(rows)==12 and all(x["expected"]==y for x,y in zip(rows,ref["records"],strict=True))
    model=ExperimentalExtractor(dict(SETTINGS,device="cpu"))
    with open(model.cfg.dataset,encoding="utf8") as f:
        training=json.load(f)["records"]
    texts={x["text"].strip() for x in training}
    entries={}
    for name in ("ingested","clean"):
        sources=[r["page"]["text"] if name=="ingested" else r["expected"]["source"] for r in rows]
        corpus=Corpus([SimpleNamespace(text=x,spans=[]) for x in sources],model.tokenizer,model.cfg)
        diagnostics=[]
        predictions=predict_corpus(model.model,corpus,model.cfg.batch_size,model.device,diagnostics)
        for r,p,diag in zip(rows,predictions,diagnostics,strict=True):
            entries.setdefault(r["id"],{})[name]=dict(raw=diag["raw"],rejected=diag["rejected"],decoded=p,
                raw_score=score(r["expected"],diag["raw"]),decoded_score=score(r["expected"],p))
    output=dict(labels=list(LABELS),records=entries,training_source_records=len(training),
                exact_overlaps=[x["id"] for x in ref["records"] if x["source"].strip() in texts],
                seconds=round(perf_counter()-start,3))
    (ROOT/"neural.json").write_text(json.dumps(output,ensure_ascii=False,indent=2),"utf8")
    print(output["labels"],output["exact_overlaps"],output["seconds"])
    for uid,data in entries.items():
        print(uid,[(x["raw_score"]["tp"],x["decoded_score"]["tp"],x["decoded_score"]["predicted"]) for x in data.values()])

if __name__=="__main__":
    main()
