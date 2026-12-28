"""Isolated fictional-only Qwen comparison. Raw drafts are not patient-facing output."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from medstory.explanations import ExplanationRequest, generate
from scripts.planning.fixtures import FIXTURES, fixture

OUT = Path("docs/audit/explanations")


def save(path,content):
    path.write_text(json.dumps(content,indent=2,ensure_ascii=False),encoding="utf8")


def evaluate(mode,version=None):
    tag = version or mode
    OUT.mkdir(parents=True,exist_ok=True)
    rows = []
    for name in FIXTURES:
        snapshot,_ = fixture(name)
        def capture(scene,check,raw,parsed):
            rows.append(dict(fixture=name,scene_type=scene.scene_type,**check.model_dump(),
                expected_facts=scene.patient_fact_ids,expected_evidence=scene.medical_evidence_ids,
                template=getattr(scene,"narration_"+check.language),raw=raw,
                draft=parsed.model_dump() if parsed else None))
        started = perf_counter()
        result = generate(snapshot,ExplanationRequest(revision=snapshot.revision,mode=mode),observer=capture)
        for row in rows:
            if row["fixture"]==name:
                scene = next(s for s in result.video_plan.scenes if s.scene_id==row["scene_id"])
                row["released"] = getattr(scene,"narration_"+row["language"])
        save(OUT/f"{name}-{tag}-plan.json",result.model_dump())
        print(name,mode,len(result.video_plan.scenes),round(perf_counter()-started,2),flush=True)
        save(OUT/f"{tag}-raw.json",rows)
    counts = {}
    for lang in ("en","ar"):
        subset = [r for r in rows if r["language"]==lang]
        ms = [r["latency_ms"] for r in subset]
        counts[lang] = dict(total=len(subset),accepted=sum(r["result"]=="accepted" for r in subset),
            fallback=sum(r["result"]=="template_fallback" for r in subset),
            changed=sum(r["released"]!=r["template"] for r in subset),
            accepted_transitions=sum(bool(r["draft"] and r["draft"]["transition"]) and r["result"]=="accepted"
                                     for r in subset),reasons=Counter(e for r in subset for e in r["reasons"]),
            median_ms=round(median(ms),2),max_ms=max(ms),total_ms=round(sum(ms),2))
    save(OUT/f"{tag}-metrics.json",counts)
    print(counts,flush=True)


if __name__=="__main__":
    import sys
    if sys.argv[1:]:
        evaluate("constrained",sys.argv[1])
    else:
        for strategy in ("free","constrained"):
            evaluate(strategy)
