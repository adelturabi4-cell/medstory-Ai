"""Read-only live verification for a human-reviewed sample. Does not submit decisions."""
import hashlib
import json
from pathlib import Path
from time import perf_counter

import httpx

from medstory.gateway import VerifiedFacts
from medstory.planning import VideoPlan, Understanding, validate, understand

OUT = Path("docs/audit/planning")
SAMPLE = Path("data/integration/MedStory-Sample-Report.pdf")


def run(token):
    if not token or not token.isalnum():
        raise ValueError("Expected the current sample review ID")
    with httpx.Client(base_url="http://127.0.0.1:8012",timeout=45,trust_env=False) as c:
        def request(path,payload=None):
            start = perf_counter()
            response = c.post(path,json=payload) if payload else c.get(path)
            response.raise_for_status()
            return response.json()["data"],round((perf_counter()-start)*1000,2)
        snapshot,_ = request("/v1/verified-facts/"+token)
        facts = VerifiedFacts.model_validate(snapshot)
        if not facts.facts:
            raise ValueError("Waiting for explicit human fact-level review")
        digest = hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
        if any(f.source.document_sha256!=digest for f in facts.facts):
            raise ValueError("This review is for a different document")
        path = "/v1/fact-reviews/"+token
        summary,summary_time = request(path+"/understanding",dict(revision=facts.revision))
        info = Understanding.model_validate(summary)
        assert info==understand(facts)
        results = dict(accepted_count=len(facts.facts),revision=facts.revision,summary_ms=summary_time)
        for mode in ("template","local"):
            result,elapsed = request(path+"/video-plan",dict(revision=facts.revision,strategy=mode))
            video = VideoPlan.model_validate(result)
            validate(video,info)
            reviewed = {f.fact_id for f in facts.facts}
            assert {i for scene in video.scenes for i in scene.patient_fact_ids}==reviewed
            assert all(s.source_references or s.medical_evidence_ids for s in video.scenes)
            assert all(len(s.narration_en)<len(SAMPLE.read_bytes()) for s in video.scenes)
            for scene in video.scenes:
                if scene.scene_type=="laboratory":
                    lab = next(f.measurement for f in facts.facts if f.fact_id==scene.patient_fact_ids[0])
                    for lang in (scene.narration_en,scene.narration_ar):
                        assert all(v in lang for v in (lab.value,lab.unit,*(lab.reference_interval or [])))
            results[mode] = dict(strategy=video.strategy,scenes=len(video.scenes),elapsed_ms=elapsed)
            (OUT/("reviewed-sample-"+mode+".json")).write_text(video.model_dump_json(indent=2),encoding="utf8")
        (OUT/"reviewed-sample-summary.json").write_text(info.model_dump_json(indent=2),encoding="utf8")
        (OUT/"reviewed-sample-check.json").write_text(json.dumps(results,indent=2),encoding="utf8")
        print(results)


if __name__=="__main__":
    from getpass import getpass
    run(getpass("Current review ID: "))
