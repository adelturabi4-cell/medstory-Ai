"""Render the fictional, bilingual 20–30 second medical asset-library preview."""
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import video
import voice
import verify
import azure_voice
from medical_asset_registry import asset_by_id


SOURCE = ROOT / "input" / "fixtures" / "myocardial_infarction"
OUTPUT = ROOT / "preview" / "azure-bilingual"
NARRATION = {
    "scene-01": {
        "en": "Your report lists myocardial infarction.",
        "ar": "يذكر تقريرك احتشاء عضلة القلب.",
    },
    "scene-03": {
        "en": "The heart pumps blood around the body.",
        "ar": "يضخ القلب الدم إلى أنحاء الجسم.",
    },
    "scene-04": {
        "en": (
            "An interruption in blood flow through a coronary artery can reduce "
            "the oxygen reaching the heart muscle."
        ),
        "ar": "انقطاع الدم عبر الشريان التاجي قد يقلل الأكسجين في عضلة القلب.",
    },
    "scene-06": {
        "en": (
            "Your troponin I was 38 nanograms per liter. "
            "That’s above the stated range of 0 to 16."
        ),
        "ar": "بلغ التروبونين آي 38 نانوغراما لكل لتر، فوق المجال المرجعي من صفر إلى 16.",
    },
}


def read_json(path):
    return json.loads(path.read_text("utf-8"))


def main():
    source_plan = read_json(SOURCE / "video_plan.json")
    facts = read_json(SOURCE / "verified_facts.json")
    plan = deepcopy(source_plan)
    plan["scenes"] = [
        deepcopy(scene)
        for scene in source_plan["scenes"]
        if scene["scene_id"] in NARRATION
    ]
    if [scene["scene_id"] for scene in plan["scenes"]] != list(NARRATION):
        raise ValueError("The fictional myocardial-infarction preview fixture changed")
    for scene in plan["scenes"]:
        for language, text in NARRATION[scene["scene_id"]].items():
            scene[f"narration_{language}"] = text

    OUTPUT.mkdir(parents=True, exist_ok=True)
    media = {}
    for language in ("en", "ar"):
        voice.make(language, plan=plan, out=OUTPUT)
        video.make(
            language,
            plan=plan,
            out=OUTPUT,
            fictional=True,
            verified_facts=facts,
        )
        media[language] = verify.checks(
            language, out=OUTPUT, plan=plan, verified_facts=facts
        )
        duration = media[language]["duration_seconds"]
        if not 20 <= duration <= 30:
            raise RuntimeError(
                f"The {language} preview is {duration:.2f} seconds; expected 20–30 seconds"
            )

    selected_ids = sorted({
        asset_id
        for language_result in media.values()
        for scene in language_result["scenes"]
        for asset_id in scene["visual_plan"]["asset_ids"]
    })
    selected_assets = []
    for asset_id in selected_ids:
        asset = asset_by_id(asset_id)
        if asset is None:
            raise ValueError(f"Selected preview asset is not in the registry: {asset_id}")
        selected_assets.append({
            "asset_id": asset.asset_id,
            "name": asset.asset_name,
            "source_url": asset.source_url,
            "license": asset.license,
            "license_url": asset.license_url,
            "attribution": asset.attribution,
            "local_path": asset.local_path,
        })
    voice_manifest = {
        language: {
            "provider": read_json(OUTPUT / f"timing-{language}.json").get("provider"),
            "voice": azure_voice.voice_name(language) if azure_voice.configured() else None,
            "fallback_provider": "piper",
        }
        for language in ("en", "ar")
    }
    manifest = {
        "schema_version": "1.0",
        "status": "rendered_and_decoded",
        "fictional": True,
        "clinical_validation": False,
        "source_fixture": "input/fixtures/myocardial_infarction",
        "scene_ids": [scene["scene_id"] for scene in plan["scenes"]],
        "verified_laboratory_result": "Troponin I 38 ng/L; stated reference interval 0–16 ng/L",
        "selected_asset_ids": selected_ids,
        "selected_assets": selected_assets,
        "narration": {
            "provider_region": "germanywestcentral",
            "languages": voice_manifest,
            "external_processing": "fictional_medical_text_only",
        },
        "distribution": "Private review only; Arabic and English Azure voice distribution terms should be checked against the selected Speech resource plan",
        "media": media,
    }
    (OUTPUT / "preview_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        "Preview complete:",
        ", ".join(
            f"{language}={media[language]['duration_seconds']:.2f}s"
            for language in ("en", "ar")
        ),
        "assets=" + str(len(selected_ids)),
        flush=True,
    )


if __name__ == "__main__":
    main()
