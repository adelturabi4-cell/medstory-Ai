"""Render a short bilingual quality demo from the fictional verified fixture."""
from __future__ import annotations

import json
import shutil
import av
from PIL import Image, ImageDraw
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import azure_voice
import video
import verify
from medical_asset_registry import asset_by_id, load_groups
from scene_planner import plan_scene

SOURCE = ROOT / "input" / "fixtures" / "primary"
REFERENCE = ROOT / "preview" / "visual-quality-approval"
OUTPUT = ROOT / "preview" / f"visual-quality-approval-{time.time_ns()}"
LAB_NAMES = {"HbA1c", "Fasting glucose", "Serum creatinine", "eGFR"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def source_references(facts: dict, fact_ids: list[str]) -> list[dict]:
    lookup = {fact["fact_id"]: fact for fact in facts["facts"]}
    return [lookup[fact_id]["source"] for fact_id in fact_ids]


def create_plan(source_plan: dict, facts: dict) -> dict:
    lookup = {fact["fact_id"]: fact for fact in facts["facts"]}
    condition_ids = [
        fact_id for fact_id in ("f1", "f2")
        if lookup[fact_id].get("condition_id")
    ]
    measurements = {
        fact["measurement"]["name"]: fact
        for fact in facts["facts"]
        if fact.get("label") == "laboratory"
        and isinstance(fact.get("measurement"), dict)
        and fact["measurement"].get("name") in LAB_NAMES
    }
    if set(measurements) != LAB_NAMES:
        raise ValueError("The fictional preview requires its four verified lab measurements")

    hba1c = measurements["HbA1c"]["measurement"]
    glucose = measurements["Fasting glucose"]["measurement"]
    creatinine = measurements["Serum creatinine"]["measurement"]
    egfr = measurements["eGFR"]["measurement"]
    condition_names = {
        "t2d": ("type 2 diabetes", "داء السكري من النوع الثاني"),
        "ckd": ("chronic kidney disease", "مرض الكلى المزمن"),
    }
    names = [
        condition_names[lookup[fact_id]["condition_id"]]
        for fact_id in condition_ids
        if lookup[fact_id]["condition_id"] in condition_names
    ]
    if not names:
        raise ValueError("No verified conditions were found in the fictional fixture")
    conditions_en = " and ".join(name[0] for name in names)
    conditions_ar = " و".join(name[1] for name in names)
    lab_ids = [measurements[name]["fact_id"] for name in (
        "HbA1c", "Fasting glucose", "Serum creatinine", "eGFR"
    )]

    scenes = [
        {
            "scene_id": "quality-01-body",
            "scene_type": "documented_condition",
            "title": {"en": "Whole-body context", "ar": "نظرة عامة على الجسم"},
            "on_screen_text": {
                "en": "Documented conditions · organs discussed next",
                "ar": "الحالات الموثقة · الأعضاء التي سنتناولها",
            },
            "narration_en": (
                f"This fictional report documents {conditions_en}. "
                "We begin with the whole body, then focus on the pancreas and kidneys. "
                "The highlight provides anatomical orientation; it does not depict "
                "patient-specific organ damage."
            ),
            "narration_ar": (
                f"يوثق هذا التقرير الخيالي {conditions_ar}. "
                "نبدأ بنظرة عامة على الجسم، ثم ننتقل إلى البنكرياس والكليتين. "
                "يساعد التمييز البصري على تحديد الموقع التشريحي ولا يصور ضررًا خاصًا بالمريض."
            ),
            "patient_fact_ids": condition_ids,
            "source_references": source_references(facts, condition_ids),
            "anatomical_targets": [],
            "medical_evidence_ids": [],
            "camera_instructions": "establish whole body, then focus on verified condition targets",
            "animation_instructions": "highlight anatomical location only; do not depict damage",
            "review_status": "requires_review",
        },
        {
            "scene_id": "quality-02-pancreas",
            "scene_type": "organ_function",
            "title": {"en": "Pancreas and insulin", "ar": "البنكرياس والإنسولين"},
            "on_screen_text": {
                "en": "General function · insulin release",
                "ar": "وظيفة عامة · إفراز الإنسولين",
            },
            "narration_en": (
                "In general, the pancreas releases insulin into the bloodstream. "
                "Insulin acts as a signal that helps the body's cells take in glucose. "
                "This is a normal-function explanation, not a scan of this patient's pancreas."
            ),
            "narration_ar": (
                "بوجه عام، يفرز البنكرياس الإنسولين إلى مجرى الدم. "
                "ويعمل الإنسولين إشارةً تساعد خلايا الجسم على أخذ الجلوكوز. "
                "هذا شرح للوظيفة الطبيعية وليس تصويرًا لبنكرياس المريض."
            ),
            "patient_fact_ids": [],
            "source_references": [],
            "anatomical_targets": ["pancreas"],
            "medical_evidence_ids": ["t2d.function"],
            "camera_instructions": "push from the body context to the pancreas",
            "animation_instructions": "select only verified normal-function animations",
            "review_status": "requires_review",
        },
        {
            "scene_id": "quality-03-cellular",
            "scene_type": "organ_function",
            "title": {"en": "Glucose enters cells", "ar": "انتقال الجلوكوز إلى الخلايا"},
            "on_screen_text": {
                "en": "Insulin signaling · glucose transport",
                "ar": "إشارة الإنسولين · نقل الجلوكوز",
            },
            "narration_en": (
                "At the cell surface, insulin signaling helps glucose transporters move "
                "glucose from the blood into cells, where it can be used for energy. "
                "The moving particles are a general educational model, not patient-specific data."
            ),
            "narration_ar": (
                "على سطح الخلية، تساعد إشارة الإنسولين نواقل الجلوكوز على نقله "
                "من الدم إلى الخلايا لاستخدامه في الطاقة. "
                "الجسيمات المتحركة نموذج تعليمي عام وليست بيانات خاصة بالمريض."
            ),
            "patient_fact_ids": [],
            "source_references": [],
            "anatomical_targets": ["cells", "bloodstream"],
            "medical_evidence_ids": ["t2d.function"],
            "camera_instructions": "transition from organ scale to cellular scale",
            "animation_instructions": "show normal insulin signaling and glucose transport",
            "review_status": "requires_review",
        },
        {
            "scene_id": "quality-04-filtration",
            "scene_type": "organ_function",
            "title": {"en": "Kidney filtration", "ar": "ترشيح الكلى"},
            "on_screen_text": {
                "en": "Kidneys · nephron filtration",
                "ar": "الكليتان · ترشيح النيفرون",
            },
            "narration_en": (
                "Each kidney contains many nephrons. Blood is filtered at tiny structures "
                "called glomeruli, and useful water and substances are reabsorbed along "
                "the tubules. This illustrates general kidney function, not an individual's damage."
            ),
            "narration_ar": (
                "تحتوي كل كلية على عدد كبير من النيفرونات. يُرشح الدم في تراكيب دقيقة "
                "تسمى الكبيبات، ثم يعاد امتصاص الماء والمواد المفيدة على امتداد الأنابيب. "
                "هذا توضيح لوظيفة الكلى عمومًا وليس لضرر لدى شخص بعينه."
            ),
            "patient_fact_ids": [],
            "source_references": [],
            "anatomical_targets": ["kidneys", "nephrons"],
            "medical_evidence_ids": ["ckd.function"],
            "camera_instructions": "move from kidney anatomy to the nephron",
            "animation_instructions": "show general filtration and flow; no patient-specific lesion",
            "review_status": "requires_review",
        },
        {
            "scene_id": "quality-05-laboratory",
            "scene_type": "laboratory",
            "title": {"en": "Results recorded in the report", "ar": "النتائج الواردة في التقرير"},
            "on_screen_text": {
                "en": "Measured values · supplied reference intervals only",
                "ar": "القياسات · المجالات المرجعية المذكورة فقط",
            },
            "narration_en": (
                f"The report records HbA1c at {hba1c['value']} percent and fasting glucose "
                f"at {glucose['value']} milligrams per deciliter. Serum creatinine is "
                f"{creatinine['value']} milligrams per deciliter, and eGFR is "
                f"{egfr['value']} milliliters per minute per 1.73 square meters. "
                "The chart shows reference intervals only where the report supplied them. "
                "These values are not used here to infer a diagnosis."
            ),
            "narration_ar": (
                f"يسجل التقرير الهيموغلوبين السكري HbA1c بقيمة {hba1c['value']} بالمئة، "
                f"والجلوكوز الصائم بقيمة {glucose['value']} مليغرامًا لكل ديسيلتر. "
                f"ويبلغ كرياتينين المصل {creatinine['value']} مليغرامًا لكل ديسيلتر، "
                f"ويبلغ معدل الترشيح الكبيبي eGFR {egfr['value']} ملليلترًا في الدقيقة "
                "لكل 1.73 متر مربع. يعرض الرسم المجالات المرجعية التي ذكرها التقرير فقط. "
                "ولا تُستخدم هذه القيم هنا لاستنتاج تشخيص."
            ),
            "patient_fact_ids": lab_ids,
            "source_references": source_references(facts, lab_ids),
            "anatomical_targets": [],
            "medical_evidence_ids": [],
            "camera_instructions": "hold on an animated laboratory visualization",
            "animation_instructions": "animate reported measurements against supplied intervals only",
            "review_status": "requires_review",
        },
    ]
    return {**source_plan, "scenes": scenes}


def reuse_narration(plan, language):
    """Copy only the approved fictional recording and its synchronized sidecars."""
    previous = read_json(REFERENCE / "visual_quality_report.json")
    timing = read_json(REFERENCE / f"timing-{language}.json")
    if (timing["provider"] != "azure" or previous["azure_voices"][language] != azure_voice.DEFAULT_VOICE[language]
            or not previous["fictional"] or read_json(REFERENCE / "visual_scene_plan.json") != plan):
        raise ValueError("The approved recording does not match this fictional plan")
    files = [f"narration-{language}.wav", f"transcript-{language}.txt",
             f"subtitles-{language}.srt", f"subtitles-{language}.vtt", f"timing-{language}.json"]
    files.extend(scene["audio"] for scene in timing["scenes"])
    if verify.digest(REFERENCE / files[0]) != previous["media"][language]["audio"]["sha256"]:
        raise ValueError("Approved narration checksum mismatch")
    for name in files:
        destination = OUTPUT / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REFERENCE / name, destination)


def screenshot_scenes(language: str) -> dict[str, str]:
    """Decode the delivered MP4, including cut points and different animation phases."""
    render = read_json(OUTPUT / f"render-{language}.json")
    folder = OUTPUT / "screenshots" / language
    folder.mkdir(parents=True, exist_ok=True)
    samples = {}
    for number, scene in enumerate(render["scenes"], 1):
        start, end = scene["start_frame"], scene["end_frame"]
        shots = scene["shots"]
        boundaries = [start, end]
        if scene["cut_frame"]:
            cut = scene["cut_frame"]
            boundaries.insert(1, cut)
            if len(shots) == 3:
                boundaries.insert(1, start + round((cut-start)*.72))
        for shot, left, right in zip(shots, boundaries, boundaries[1:]):
            if shot == "cellular":
                samples[left+28] = f"{number:02d}-receptor-{left+28:04d}"
                samples[left+101] = f"{number:02d}-uptake-{left+101:04d}"
                continue
            fractions = (.18, .87) if shot == "body" else (.35, .65) if shot == "filtration" else (.5,)
            for fraction in fractions:
                at = left + round(fraction*(right-left))
                samples[at] = f"{number:02d}-{shot}-{at:04d}"
        if number > 1:
            samples[start+7] = f"{number:02d}-transition-{start+7:04d}"
    generated = {}
    sheet = Image.new("RGB", (1440, 300*((len(samples)+2)//3)), video.BG)
    draw = ImageDraw.Draw(sheet)
    with av.open(str(OUTPUT / render["video"])) as clip:
        for frame in clip.decode(video=0):
            at = round(frame.time*video.FPS)
            if at not in samples:
                continue
            label = samples[at]
            image = frame.to_image()
            path = folder / f"{label}.png"
            image.save(path)
            if not video.rendered_image_is_visible(path):
                raise ValueError(f"Blank playback frame {label}")
            cell = len(generated)
            x, y = cell%3*480, cell//3*300
            sheet.paste(image.resize((480,270),Image.Resampling.LANCZOS),(x,y))
            draw.text((x+10,y+285),f"{label}   {at/video.FPS:.2f} s",font=video.font(17),
                      anchor="lm",fill=video.WHITE)
            generated[label] = path.relative_to(OUTPUT).as_posix()
    if len(generated)!=len(samples):
        raise ValueError("Missing playback sample")
    sheet.save(OUTPUT / f"contact-sheet-{language}.png")
    return generated


def main() -> None:
    global OUTPUT
    start = time.monotonic()
    if len(sys.argv)>1:
        OUTPUT = ROOT / "preview" / Path(sys.argv[1]).name
    source_plan = read_json(SOURCE / "video_plan.json")
    facts = read_json(SOURCE / "verified_facts.json")
    plan = create_plan(source_plan, facts)
    OUTPUT.mkdir(parents=True, exist_ok=False)
    (OUTPUT / "visual_scene_plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    results = {}
    voice_seconds = {}
    render_seconds = {}
    screenshots = {}
    for language in ("en", "ar"):
        voice_start = time.monotonic()
        reuse_narration(plan, language)
        voice_seconds[language] = round(time.monotonic() - voice_start, 3)
        timing = read_json(OUTPUT / f"timing-{language}.json")
        if timing.get("provider") != "azure":
            raise RuntimeError(f"Azure narration was not used for {language}; preview halted")

        render_start = time.monotonic()
        video.make(
            language, plan=plan, out=OUTPUT,
            fictional=True, verified_facts=facts,
        )
        render_seconds[language] = round(time.monotonic() - render_start, 3)
        results[language] = verify.checks(
            language, out=OUTPUT, plan=plan, verified_facts=facts
        )
        screenshots[language] = screenshot_scenes(language)

    visual_plans = {
        scene["scene_id"]: plan_scene(scene, facts).model_dump()
        for scene in plan["scenes"]
    }
    (OUTPUT / "visual_scene_plan.json").write_text(
        json.dumps({**plan, "visual_plans":visual_plans}, ensure_ascii=False, indent=2),encoding="utf8")
    selected_ids = sorted({
        asset_id for visual in visual_plans.values()
        for asset_id in visual["asset_ids"]
    })
    selected_assets = []
    model_ids = set()
    animation_ids = set()
    illustration_ids = set()
    for asset_id in selected_ids:
        asset = asset_by_id(asset_id)
        if asset is None:
            raise ValueError(f"Planner selected an unregistered asset: {asset_id}")
        if asset.media_type == "illustration":
            illustration_ids.add(asset_id)
        if (
            asset.media_type in {"model", "anatomy", "anatomical_model"}
            and asset_id in load_groups()
        ):
            model_ids.add(asset_id)
        if asset.media_type == "animation":
            animation_ids.add(asset_id)
        selected_assets.append({
            "asset_id": asset_id,
            "name": asset.asset_name,
            "media_type": asset.media_type,
            "license": asset.license,
            "license_status": asset.license_status,
            "commercial_use_compatible": asset.commercial_use_compatible,
            "source_url": asset.source_url,
            "license_url": asset.license_url,
            "sha256": asset.sha256,
            "attribution": asset.attribution,
            "local_path": asset.local_path,
        })

    report = {
        "schema_version": "1.0",
        "status": "rendered_and_decoded",
        "fictional": True,
        "clinical_validation": False,
        "source_fixture": "input/fixtures/primary",
        "azure_voices": {
            "en": azure_voice.DEFAULT_VOICE["en"],
            "ar": azure_voice.DEFAULT_VOICE["ar"],
            "fallback": "Piper remains available but was not used for these outputs",
        },
        "visual_planning": {
            "mode": "deterministic verified-facts planner",
            "qwen_routing_enabled": False,
            "asset_selection_is_concept_scoped": True,
            "patient_specific_damage_depicted": False,
        },
        "selection_counts": {
            "distinct_registry_assets": len(selected_ids),
            "distinct_3d_model_groups": len(model_ids),
            "distinct_illustrations": len(illustration_ids),
            "registered_physiological_animation_assets": len(animation_ids),
            "scene_count": len(plan["scenes"]),
        },
        "generation_seconds": {
            "approved_audio_copy": voice_seconds,
            "azure_requests": 0,
            "video_render_and_validation": render_seconds,
            "end_to_end_wall": round(time.monotonic() - start, 3),
        },
        "media": results,
        "screenshots": screenshots,
        "selected_assets": selected_assets,
        "limitations": [
            "The pancreas model is anatomical context; insulin and glucose motion are separate educational mechanisms.",
            "Procedural physiology loops are explanatory schematics, not patient-specific simulations.",
            "No new lesion, diagnosis, or anatomical damage was inferred from laboratory results.",
            "The five-scene demonstration is for human visual approval, not a complete medical video.",
        ],
    }
    (OUTPUT / "visual_quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (OUTPUT / "asset-relevance.json").write_text(json.dumps({
        "scenes":visual_plans,"assets":selected_assets,
        "render_sources":{"pancreas":"BodyParts3D FJ1895, FJ2629 and FJ2630",
            "kidneys":"BodyParts3D renal pair and vessels",
            "glucose":"Cached Blender bloodstream cutaway with insulin and glucose symbols",
            "cellular":"src/physiology.py receptor binding, vesicle insertion and glucose uptake",
            "filtration":"src/physiology.py capillary, capsule, tubule and reabsorption",
            "illustration":"Pancreatic tissue micrograph, cropped to fit the video"},
        "clinical_validation": False},ensure_ascii=False,indent=2),encoding="utf8")
    (OUTPUT / "performance.json").write_text(json.dumps({
        "timings": report["generation_seconds"],
        "profiles": {lang:read_json(OUTPUT / f"render-{lang}.json")["profile"] for lang in results},
        "shared_assets":"CPU Cycles stills, existing bloodstream frames, cached 144-frame procedural loops",
        "verification_and_sheets_seconds":round(report["generation_seconds"]["end_to_end_wall"]-
            sum(render_seconds.values())-sum(voice_seconds.values()),3),
        "prior_english_asset_seconds":read_json(REFERENCE / "render-en.json")["profile"]["asset_preparation_seconds"],
        "gpu":"RTX 4050 Laptop 6141 MiB. No Qwen or GPU rendering requested."
    },indent=2),encoding="utf8")
    print(json.dumps({
        "output": str(OUTPUT),
        "en_duration_seconds": results["en"]["duration_seconds"],
        "ar_duration_seconds": results["ar"]["duration_seconds"],
        "model_groups": len(model_ids),
        "illustrations": len(illustration_ids),
        "physiological_animations": len(animation_ids),
        "screenshots": screenshots,
        "generation_seconds": report["generation_seconds"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
