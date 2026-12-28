"""Rebuild the bilingual comparison from the archived fictional review, offline."""
import json
from pathlib import Path
import re

from medstory.planning import PlanningRequest, VerifiedFacts, VideoPlan, understand, validate
from medstory.storytelling import story

SOURCE = Path("docs/audit/acceptance/DEMO-EN-021.json")
OUTPUT = Path("docs/audit/story/DEMO-EN-021.json")
DEMO = Path("medstory/demo.html")


def main():
    original = json.loads(SOURCE.read_text("utf8"))
    if not original["fictional"] or not original["simulated_review"] or original["clinical_validation"]:
        raise ValueError("Expected the fictional simulated review")
    snapshot = VerifiedFacts.model_validate(original["verified_facts"])
    before = VideoPlan.model_validate(original["template_plan"])
    validate(before, understand(snapshot))
    after = story(snapshot, PlanningRequest(revision=snapshot.revision))
    result = {key:original[key] for key in ("sample","fictional","simulated_review","human_review",
                                            "clinical_validation","verified_facts")}
    result.update(before=before.model_dump(),after=after.model_dump())
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n","utf8")
    report = ["# DEMO-EN-021 · Clinical follow-up", "",
              "Fictional report with simulated review. No clinical validation.", "",
              "Each paragraph contains one complete scene. Durations are estimates."]
    for lang,language in (("en","English"),("ar","العربية")):
        for title,video in (("Before · Template",before),("After · Story",after)):
            seconds = sum(s.duration_seconds for s in video.scenes)
            report.extend(["",f"## {language} · {title} · {len(video.scenes)} scenes · {seconds} s",""])
            for row in video.scenes:
                report.extend([getattr(row,"narration_"+lang),""])
    Path("docs/DEMO-EN-021_STORY.md").write_text("\n".join(report),"utf8")
    html = DEMO.read_text("utf8")
    match = re.search(r'<script id="acceptance-data" type="application/json">(.*?)</script>',html,re.S)
    archive = json.loads(match[1])
    archive["story"] = result["after"]["scenes"]
    archive["summary"]["story"] = {
        lang:"\n".join(getattr(s,"narration_"+lang) for s in after.scenes) for lang in ("en","ar")}
    content = json.dumps(archive,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    DEMO.write_text(html[:match.start(1)]+content+html[match.end(1):],"utf8")
    print(len(before.scenes),len(after.scenes),sum(s.duration_seconds for s in after.scenes))


if __name__=="__main__":
    main()
