"""Analyze saved predictions against the original CADEC annotations, without training."""
from collections import Counter
from pathlib import Path
import json
from medstory.schema import save_json
from scripts.datasets.import_real import cadec, ROOT


def main():
    run = Path("runs/weak-02")
    metrics = json.loads((run/"test.json").read_bytes())
    errors = [json.loads(line) for line in (run/"errors.jsonl").read_text(encoding="utf8").splitlines()]
    source = {f"cadec-{key}":spans for key,_,_,_,spans in cadec(ROOT/"raw/cadec.zip",
                                                    dict(source_types=Counter(),skipped=Counter()))}
    overlap = Counter()
    for item in errors:
        if item["source"]!="CADEC" or item["kind"]!="FP" or item["label"]!="symptom_type":
            continue
        hits = [k for k,a,b,t in source[item["record_id"]] if a<item["end"] and b>item["start"]]
        overlap["+".join(sorted(set(hits))) or "none"] += 1
    comparison = {}
    for src in ("pmc_automatic","cadec_source"):
        labels = metrics[src]["constrained"]["labels"]
        covered = [labels[k] for k in ("symptom_type","condition")]
        support = sum(x["support"] for x in covered)
        predicted = sum(x["predicted"] for x in covered)
        correct = sum(x["correct"] for x in covered)
        comparison[src] = dict(support=support,predicted=predicted,correct=correct,
                               f1=2*correct/(support+predicted),
                               unsupported_heads=sum(x["predicted"] for x in labels.values() if not x["support"]))
    result = dict(shared_heads=comparison,cadec_symptom_fp_overlapping_source_labels=overlap)
    save_json("data/integration/gap.json",result)
    print(result)


if __name__=="__main__":
    main()
