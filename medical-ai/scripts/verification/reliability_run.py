"""Keep regression and fresh runs separate. No writes to the original evaluation."""
from datetime import datetime,timezone
import json
from pathlib import Path
from time import perf_counter
from fastapi.testclient import TestClient
from medstory.api import create_app
from medstory.experimental import ExperimentalExtractor, SETTINGS
from .final_run import load, run, ROOT as ORIGINAL, SEAL
from .final_freeze import sha
from .final_report import stats
from .reliability_freeze import ROOT as FRESH

FRESH_SEAL="494ed2df5078b471d92f49defa136bf0148520805be3a735aa3f7d87a2d56b51"
ROOT=FRESH.parent

def reference():
    ref=FRESH/"expected.json"
    assert sha(ref)==FRESH_SEAL and (FRESH/"expected.sha256").read_text()==FRESH_SEAL
    data=json.loads(ref.read_text("utf8"))
    for case in data["records"]:
        assert case["sha256"]==sha(FRESH/"reports"/(case["id"]+".pdf"))
    return data

def evaluate(client,source,destination,reference,seal):
    start=perf_counter()
    dest=ROOT/destination
    dest.mkdir(exist_ok=True)
    (dest/"video_plans").mkdir(exist_ok=True)
    output=dict(kind=destination,reference_sha256=seal,started=datetime.now(timezone.utc).isoformat(),
                clinical_validation=False,review="isolated_simulation",checkpoint=SETTINGS["checkpoint"],
                checkpoint_sha256=SETTINGS["sha256"],device="cpu",reports=[])
    path=dest/"results.json"
    if path.exists():
        raise ValueError("Preserve the first run. Select a new output directory.")
    for case in reference["records"]:
        print("Running",case["id"],flush=True)
        row=run(client,case,reference["targets"],report_dir=source/"reports")
        output["reports"].append(row)
        for name,video in row["plans"].items():
            (dest/"video_plans"/f"{case['id']}-{name}.json").write_text(json.dumps(video,ensure_ascii=False,indent=2),"utf8")
        output["elapsed_seconds"]=round(perf_counter()-start,3)
        path.write_text(json.dumps(output,ensure_ascii=False,indent=2),"utf8")
        print(row["id"],row["page"]["method"],row["extraction"]["counts"]["all"]["tp"],
              row["times"]["total"],row["failures"],flush=True)
    rows=output["reports"]
    groups={"all":rows,"ar":[r for r in rows if r["expected"]["lang"]=="ar"],
            "en":[r for r in rows if r["expected"]["lang"]=="en"]}
    output["aggregate"]={name:stats(group) for name,group in groups.items()}
    path.write_text(json.dumps(output,ensure_ascii=False,indent=2),"utf8")

def main():
    checksum=sha(ORIGINAL/"results.json")
    reg=load()
    fresh=reference()
    app=create_app(experimental=lambda:ExperimentalExtractor(dict(SETTINGS,device="cpu")))
    with TestClient(app) as client:
        evaluate(client,ORIGINAL,"regression",reg,SEAL)
        evaluate(client,FRESH,"fresh",fresh,FRESH_SEAL)
    assert checksum==sha(ORIGINAL/"results.json")
    load()
    reference()
    print("Original results unchanged",checksum)

if __name__=="__main__":
    main()
