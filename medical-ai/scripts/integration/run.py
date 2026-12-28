"""Exercise the live experimental server with frozen fictional references."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import httpx
from medstory.schema import save_json

ROOT = Path("data/integration")
REFERENCE = "d681701162d1b45051bb99944606fd7174a93f4f2bf4d45a7239abd4ed904e0e"
REGIONS = dict(ischemic_stroke="brain",myocardial_infarction="heart",ckd="kidneys",t2d=None)


def call(client, path, **payload):
    response = client.post("/v1/"+path,**payload)
    response.raise_for_status()
    result = response.json()
    assert result["ok"] and result["error"] is None
    return result


def compare(expected, actual, field="label"):
    def keys(items):
        return Counter((s[field],s["text"]) for s in items)
    a,b = keys(expected),keys(actual)
    return dict(correct=sum((a&b).values()),expected=sum(a.values()),predicted=sum(b.values()),
                missed=list((a-b).elements()),extra=list((b-a).elements()))


def check_source(items, text):
    for item in items:
        assert text[item["start"]:item["end"]] == item["text"]
        assert item["status"]=="unverified_mention"
        if item.get("confidence") is not None:
            assert "review_required" in item["flags"]


def run_case(client, case, reference):
    row = reference["record"]
    name = row["id"]
    file = ROOT/"reports"/case["file"]
    raw = file.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==reference["pdf_sha256"]
    fields = dict(source_id=name,language=case["language"],mode="experimental")
    doc = call(client,"documents",data=fields,files={"file":(file.name,raw,"application/pdf")})
    data = doc["data"]
    assert doc["mode"]=="experimental" and data["source_id"]==name and data["source_kind"]=="document"
    pages = data["pages"]
    assert len(pages)==len(case["pages"])
    assert all(p["method"]==case["method"] for p in pages)
    mentions, labs, conditions, missing_lines = [],[],[],[]
    sources = []
    for p,lines in zip(pages,case["pages"],strict=True):
        text = p["text"]
        check_source(p["mentions"]+p["observations"]+p["condition_mentions"],text)
        mentions.extend(p["mentions"])
        labs.extend(p["observations"])
        conditions.extend(p["condition_mentions"])
        missing_lines.extend(line for line in lines if line not in text)
        if text.strip():
            sources.append(dict(source_id=name,source_kind="document",page=p["page"],text=text))
    # Direct text isolates the model from the document reader. The original scenario is
    # also the checked transcription for the script, including any OCR corrections.
    request = dict(source_id=name,text=row["text"],mode="experimental")
    direct = call(client,"symptoms",json=request)
    check_source(direct["data"]["mentions"],row["text"])
    assert direct["data"]["source_kind"]=="patient"
    intended = [s for s in row["spans"] if s["label"]=="condition"]
    literal = direct["data"]["condition_mentions"]
    assert compare(intended,literal)["correct"]==len(intended)==len(literal)
    for item in literal+conditions+[s for s in mentions+direct["data"]["mentions"] if s["label"]=="condition"]:
        assert any(s["condition_id"]==item["condition_id"] and s["text"]==item["text"] for s in intended)
        assert item["educational_anatomy"]["region"] == REGIONS[item["condition_id"]]
    flags = []
    for label,flag in reference["flags"].items():
        expected = next(s for s in row["spans"] if s["label"]==label)
        matches = literal if label=="condition" else direct["data"]["mentions"]
        if not any(s["text"]==expected["text"] and s["label"]==label and flag in s["flags"] for s in matches):
            flags.append([label,flag])
    timeline = call(client,"timeline",json={"sources":sources}) if sources else None
    assert (timeline["data"]["events"] if timeline else []) == data["events"]
    for e in data["events"]:
        assert e["source_id"]==name and pages[e["page"]-1]["text"][e["start"]:e["end"]]==e["text"]
    date = re.search(r"\d{4}-\d{2}-\d{2}",row["text"])
    dates = [e["event_date"] for e in data["events"] if e["event_date"]]
    assert dates == ([date.group()] if date else [])
    checked = [dict(source_id=name,source_kind="document",page=i+1,text="\n".join(lines),
                    confirmed=True) for i,lines in enumerate(case["pages"])]
    education = dict(language=case["language"],sources=checked)
    script = call(client,"video-script",json=education)
    explanation = call(client,"explain",json=education)
    assert script["data"]["review_required"] and explanation["data"]["review_required"]
    scenes = script["data"]["scenes"]
    assert len(scenes)==len(checked)
    for scene,src in zip(scenes,checked,strict=True):
        assert scene["source"]["quote"]==src["text"] and scene["source"]["source_id"]==name
        assert scene["source"]["page"]==src["page"] and scene["captions"]==scene["narration"]
        assert all(d["scope"]=="general_education" and d["condition_id"] in
                   {s["condition_id"] for s in intended} for d in scene["educational_definitions"])
    assert len([d for s in scenes for d in s["educational_definitions"]])==len(intended)
    result = dict(id=name,language=case["language"],method=case["method"],missing_lines=missing_lines,
                  flags_missing=flags,document=compare(row["spans"],mentions),
                  direct=compare(row["spans"],direct["data"]["mentions"]),
                  conditions=compare(intended,conditions),observations=compare(reference["observations"],labs,"kind"),
                  dates=dates,script_scenes=len(scenes),lab_only=not intended)
    return result,dict(document=doc,direct=direct,timeline=timeline,script=script,explanation=explanation,
                       requests=dict(document=fields,symptoms=request,timeline={"sources":sources},education=education))


def main():
    manifest = json.loads((ROOT/"manifest.json").read_bytes())
    data = (ROOT/"reference.json").read_bytes()
    assert hashlib.sha256(data).hexdigest()==REFERENCE
    refs = json.loads(data)
    out = ROOT/"results"
    out.mkdir(exist_ok=True)
    with httpx.Client(base_url="http://127.0.0.1:8012",timeout=60,trust_env=False) as client:
        health = client.get("/health").json()
        assert health["data"]["model_status"]=="experimental" and not health["data"]["model_ready"]
        assert health["data"]["epoch"]==4
        assert client.get("/").status_code==200 and client.get("/demo/reports/21").status_code==404
        assert client.post("/v1/symptoms",json=dict(text="Pain",source_id="test")).status_code==503
        assert client.post("/v1/video-script",json={"language":"en","sources":[]}).status_code==422
        catalog = client.get("/v1/conditions").json()
        assert {k:v["anatomy"]["region"] for k,v in catalog["data"]["conditions"].items()}==REGIONS
        results = []
        for case,reference in zip(manifest,refs,strict=True):
            item, responses = run_case(client,case,reference)
            save_json(out/(case["id"]+".json"),responses)
            results.append(item)
            print(item["id"],item["document"]["correct"],item["direct"]["correct"],
                  len(item["missing_lines"]),item["observations"]["correct"],flush=True)
        save_json(ROOT/"integration.json",dict(health=health,reference_sha256=REFERENCE,cases=results))
        save_json(ROOT/"experimental-openapi.json",client.get("/openapi.json").json())
        for lang in ("en","ar","all"):
            subset = [r for r in results if lang=="all" or r["language"]==lang]
            for key in ("document","direct","conditions","observations"):
                print(lang,key,[sum(r[key][k] for r in subset) for k in ("correct","predicted","expected")])


if __name__=="__main__":
    main()
