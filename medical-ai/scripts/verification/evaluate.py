"""Evaluate sealed fictional reports using only the local experimental FastAPI service."""
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

import httpx

from .freeze import ROOT,digest

OUT = Path("docs/audit/extraction_verification")
REFERENCE = "ed061b0182c910578c3a833c710c48f04588c96150fdd1776cd7d5402999849e"
LABELS = ("condition","symptom_type","body_region","location","duration","pain_severity","spread")
FIELDS = ("name","value","unit","reference_interval")


def scores(counts):
    tp,gold,pred = counts
    return dict(tp=tp,expected=gold,predicted=pred,fp=pred-tp,fn=gold-tp,
                precision=tp/pred if pred else None,recall=tp/gold if gold else None,
                f1=2*tp/(gold+pred) if gold+pred else None)


def key(m):
    return m["label"],m["text"],m.get("condition_id")


def lab_key(row,fields):
    def field(k):
        value = row[k]
        return tuple(value) if isinstance(value,list) else value
    return tuple(field(k) for k in fields)


def match(expected,actual):
    a,b = Counter(expected),Counter(actual)
    return [sum((a&b).values()),sum(a.values()),sum(b.values())]


def review(record,response):
    data = response["data"]
    page, = data["pages"]
    assert data["source_id"]==record["id"] and page["page"]==1
    text = page["text"]
    expected = record["entities"]
    actual = page["mentions"]
    for item in [*actual,*page["laboratory"],*data["events"]]:
        assert item["text"]==text[item["start"]:item["end"]]
    for m in actual:
        assert "review_required" in m["flags"] and m["status"]=="unverified_mention"
    for row in page["laboratory"]:
        assert all(c["text"]==text[c["start"]:c["end"]] for c in row["cells"])
        assert all(not row[k] or row[k] in row["text"] for k in ("name","value","unit"))
        assert all(x in row["text"] for x in row["reference_interval"] or [])
    for event in data["events"]:
        assert event["source_id"]==record["id"] and event["page"]==1
    assert all(m["condition_id"]==record["condition"] for m in actual if m["label"]=="condition")
    assert all(not m["educational_anatomy"].get("mesh_id") for m in actual if m["label"]=="condition")
    gold = {key(m):m for m in expected}
    observed = {key(m):m for m in actual}
    assert len(gold)==len(expected) and len(observed)==len(actual)
    counts = {"entities":match(gold.keys(),observed.keys())}
    for label in LABELS:
        counts[label] = match([k for k in gold if k[0]==label],[k for k in observed if k[0]==label])
    for status in ("documented","negated","historical","uncertain","family_history","unknown"):
        counts["condition_"+status] = match(
            [k for k,m in gold.items() if k[0]=="condition" and m["assertion"]==status],
            [k for k,m in observed.items() if k[0]=="condition" and m["assertion"]==status])
    errors = [dict(label=k[0],text=k[1],expected=gold[k]["assertion"],actual=observed[k]["assertion"])
              for k in gold.keys()&observed.keys() if gold[k]["assertion"]!=observed[k]["assertion"]]
    counts["assertion"] = [len(gold.keys()&observed.keys())-len(errors),len(gold.keys()&observed.keys()),
                           len(gold.keys()&observed.keys())]
    counts["with_assertion"] = match([(k,m["assertion"]) for k,m in gold.items()],
                                     [(k,m["assertion"]) for k,m in observed.items()])
    expected_labs,actual_labs = record["labs"],page["laboratory"]
    for field in FIELDS:
        fields = ("name",) if field=="name" else ("name",field)
        counts["lab_"+field] = match([lab_key(r,fields) for r in expected_labs],
                                     [lab_key(r,fields) for r in actual_labs])
    counts["lab_measured"] = match([lab_key(r,("name","value")) for r in expected_labs if r["value"] is not None],
                                    [lab_key(r,("name","value")) for r in actual_labs if r["value"] is not None])
    before = [lab_key(r,FIELDS) for r in expected_labs]
    after = [lab_key(r,FIELDS) for r in actual_labs]
    counts["lab_full"] = match(before,after)
    dates = [(e["event_date"],e["text"]) for e in data["events"] if e["event_date"]]
    expected_dates = [(e["date"],e["text"]) for e in record["events"]]
    assert dates==sorted(dates,key=lambda d:d[0])
    counts["dates"] = match([x[0] for x in expected_dates],[x[0] for x in dates])
    counts["dated_quote"] = match(expected_dates,dates)
    return dict(id=record["id"],language=record["language"],condition=record["condition"],
                method=page["method"],counts=counts,assertion_errors=errors,
                missed=sorted(gold.keys()-observed.keys()),extra=sorted(observed.keys()-gold.keys()),
                extra_without_literal_source=[x for x in observed.keys()-gold.keys() if x[1] not in record["source"]],
                missed_lab_rows=list((Counter(before)-Counter(after)).elements()),
                extra_lab_rows=list((Counter(after)-Counter(before)).elements()),
                missing_dated_quotes=list((Counter(expected_dates)-Counter(dates)).elements()),
                extra_dated_quotes=list((Counter(dates)-Counter(expected_dates)).elements()),
                date_order_correct=[x[0] for x in dates]==[x[0] for x in expected_dates],
                unsupported_documented_conditions=[m["text"] for k,m in observed.items()
                    if k[0]=="condition" and m["assertion"]=="documented" and
                    (k not in gold or gold[k]["assertion"]!="documented")])


def aggregate(rows):
    return {metric:scores([sum(row["counts"][metric][i] for row in rows) for i in range(3)])
            for metric in rows[0]["counts"]}


def run():
    ref = ROOT/"expected.json"
    assert digest(ref)==REFERENCE==(ROOT/"expected.sha256").read_text()
    records = json.loads(ref.read_bytes())["records"]
    for record in records:
        assert digest(ROOT/(record["id"]+".pdf"))==record["sha256"]
    OUT.mkdir(exist_ok=True)
    rows,sources = [],[]
    with httpx.Client(base_url="http://127.0.0.1:8012",timeout=90,trust_env=False) as client:
        health = client.get("/health").json()
        assert health["data"]["model_status"]=="experimental" and health["data"]["epoch"]==4
        ui = client.get("/")
        ui.raise_for_status()
        assert all(x in ui.text for x in ("p.laboratory","p.clinical_observations","m.assertion","report.events"))
        for record in records:
            filename = record["id"]+".pdf"
            content = (ROOT/filename).read_bytes()
            start = perf_counter()
            result = client.post("/v1/documents",files={"file":(filename,content,"application/pdf")},
                data={"mode":"experimental","source_id":record["id"],"language":record["language"]})
            result.raise_for_status()
            payload = result.json()
            assert payload["ok"] and payload["mode"]=="experimental"
            (OUT/(record["id"]+".json")).write_bytes(result.content)
            row = review(record,payload)
            row["elapsed_seconds"] = round(perf_counter()-start,4)
            rows.append(row)
            page = payload["data"]["pages"][0]
            sources.append(dict(page=1,source_id=record["id"],source_kind="document",text=page["text"]))
        timeline = client.post("/v1/timeline",json=dict(sources=sources))
        timeline.raise_for_status()
        (OUT/"timeline.json").write_bytes(timeline.content)
        events = timeline.json()["data"]["events"]
        assert all(e["text"]==next(s["text"] for s in sources if s["source_id"]==e["source_id"])[e["start"]:e["end"]]
                   for e in events)
        actual = [(e["event_date"],e["source_id"]) for e in events if e["event_date"]]
        expected = sorted((e["date"],r["id"]) for r in records for e in r["events"])
        assert actual==sorted(actual,key=lambda x:x[0])
        sample = client.post("/v1/documents",files={"file":("sample.pdf",Path("data/integration/MedStory-Sample-Report.pdf").read_bytes())},
                          data={"mode":"experimental","source_id":"sample","language":"en"})
        sample.raise_for_status()
        (OUT/"sample.json").write_bytes(sample.content)
        sample_page = sample.json()["data"]["pages"][0]
        labs = {r["kind"]:r for r in sample_page["laboratory"]}
        assert labs["potassium"]["flag"] is None and "ambiguous_numbers" not in labs["egfr"]["issues"]
        preview = client.post("/demo/preview",files={"file":("sample.pdf",Path("data/integration/MedStory-Sample-Report.pdf").read_bytes())})
        preview.raise_for_status()
        assert len(preview.json()["pages"])==1
    assert digest(ref)==REFERENCE
    report = dict(reference_sha256=REFERENCE,health=health,results=rows,
                  metrics={lang:aggregate([r for r in rows if r["language"]==lang]) for lang in ("en","ar")},
                  combined_timeline=dict(actual=actual,expected=expected,correct=actual==expected))
    (OUT/"evaluation.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")
    print("cases",len(rows),"time",sum(r["elapsed_seconds"] for r in rows),"timeline",actual==expected)
    for lang,metrics in report["metrics"].items():
        print(lang,[(k,m["tp"],m["expected"],m["predicted"]) for k,m in metrics.items()])


if __name__=="__main__":
    run()
