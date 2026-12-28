"""Generate deterministic visual plans for the new fictional report."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from scene_planner import plan_scene

CASE = ROOT / "cases" / "fictional-t2d-ckd-847"
plan = json.loads((CASE / "medical_story.json").read_text("utf-8"))
facts = json.loads((CASE / "verified_facts.json").read_text("utf-8"))
visual = {}
for scene in plan["scenes"]:
    visual[scene["scene_id"]] = plan_scene(scene, facts).model_dump()
(CASE / "visual_scene_plan.json").write_text(json.dumps({
    "schema_version": "1.0",
    "planner_version": "2.0",
    "strategy": "verified-facts-gated local registry",
    "patient_specific_damage": False,
    "scene_count": len(visual),
    "scenes": visual,
}, ensure_ascii=False, indent=2), "utf-8")
print(json.dumps({"scene_count": len(visual), "illustrations": sorted({x for v in visual.values() for x in v["illustrations_by_shot"].values()}), "animations": sorted({x for v in visual.values() for x in v["animation_ids"]})}, ensure_ascii=False, indent=2))
