"""Render a 90–120 second fictional, report-driven MI educational preview."""
from copy import deepcopy
import os
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import azure_voice
import video
import voice
import verify
from medical_asset_registry import asset_by_id, load_registry
from scene_planner import plan_scene

SOURCE = ROOT / "input" / "fixtures" / "myocardial_infarction"
OUTPUT = ROOT / "preview" / "extended-medical-story"

SCENES = [
    {
        "scene_id": "edu-01", "scene_type": "documented_condition", "title": {"en":"The human body", "ar":"جسم الإنسان"},
        "on_screen_text":{"en":"Whole-body overview","ar":"نظرة عامة على الجسم"}, "anatomical_targets":[],
        "patient_fact_ids":["f1"], "medical_evidence_ids":[],
        "narration_en":"We begin with a whole view of the human body. The heart sits protected inside the chest and works continuously to move blood through the body.",
        "narration_ar":"نبدأ بنظرة كاملة إلى جسم الإنسان. يقع القلب محميًا داخل الصدر ويعمل باستمرار لدفع الدم عبر أنحاء الجسم.",
    },
    {
        "scene_id":"edu-02", "scene_type":"documented_condition", "title":{"en":"What the report documents","ar":"ما يوثقه التقرير"},
        "on_screen_text":{"en":"Myocardial infarction","ar":"احتشاء عضلة القلب"}, "anatomical_targets":["heart"],
        "patient_fact_ids":["f1"], "medical_evidence_ids":["myocardial_infarction.definition"],
        "narration_en":"This fictional report documents myocardial infarction. This is a report finding, not a new diagnosis inferred by the visual system. We now follow the heart and its blood supply.",
        "narration_ar":"يوثق هذا التقرير الخيالي احتشاء عضلة القلب. هذه نتيجة واردة في التقرير، وليست تشخيصًا استنتجه نظام التصوير. سنتبع الآن القلب وإمداده الدموي.",
    },
    {
        "scene_id":"edu-03", "scene_type":"symptom", "title":{"en":"Reported symptoms","ar":"الأعراض الموثقة"},
        "on_screen_text":{"en":"Severe chest pain · left-arm spread","ar":"ألم صدري شديد · امتداد إلى الذراع الأيسر"}, "anatomical_targets":["heart"],
        "patient_fact_ids":["f2","f3","f5","f6","f9"], "medical_evidence_ids":[],
        "narration_en":"The report describes severe chest pain lasting 30 minutes and radiating to the left arm. Symptoms provide context for the report, but this animation does not portray a patient-specific lesion.",
        "narration_ar":"يصف التقرير ألمًا صدريًا شديدًا استمر ثلاثين دقيقة وانتقل إلى الذراع الأيسر. توفر الأعراض سياقًا للتقرير، لكن هذه الرسوم لا تصور ضررًا خاصًا بالمريض.",
    },
    {
        "scene_id":"edu-04", "scene_type":"organ_function", "title":{"en":"Heart anatomy","ar":"تشريح القلب"},
        "on_screen_text":{"en":"Four chambers and cardiac muscle","ar":"غرف القلب وعضلة القلب"}, "anatomical_targets":["heart","myocardium"],
        "patient_fact_ids":[], "medical_evidence_ids":["myocardial_infarction.function"],
        "narration_en":"The heart has four chambers that collect and pump blood. Its muscular walls, especially the myocardium, generate the force needed to deliver blood through the circulation.",
        "narration_ar":"للقلب أربع غرف تجمع الدم وتضخه. وتولد جدرانه العضلية، ولا سيما عضلة القلب، القوة اللازمة لإيصال الدم عبر الدورة الدموية.",
    },
    {
        "scene_id":"edu-05", "scene_type":"organ_function", "title":{"en":"Heartbeat","ar":"نبض القلب"},
        "on_screen_text":{"en":"Contraction and relaxation","ar":"انقباض واسترخاء"}, "anatomical_targets":["heart","myocardium"],
        "patient_fact_ids":[], "medical_evidence_ids":["myocardial_infarction.function"],
        "narration_en":"In one heartbeat, cardiac muscle contracts, pushes blood forward, and then relaxes to refill. The animated contraction is a general physiological example, not a measurement of this patient.",
        "narration_ar":"في نبضة واحدة تنقبض عضلة القلب و تدفع الدم إلى الأمام ثم تسترخي لإعادة امتلائها. الانقباض المتحرك مثال فسيولوجي عام وليس قياسًا لحالة هذا المريض.",
    },
    {
        "scene_id":"edu-06", "scene_type":"organ_function", "title":{"en":"Coronary circulation","ar":"الدورة التاجية"},
        "on_screen_text":{"en":"Coronary arteries supply the myocardium","ar":"الشرايين التاجية تغذي عضلة القلب"}, "anatomical_targets":["coronary_arteries","heart"],
        "patient_fact_ids":[], "medical_evidence_ids":["myocardial_infarction.function"],
        "narration_en":"The coronary arteries are small arteries on the surface of the heart. They carry oxygen-rich blood into the cardiac muscle so that it can contract.",
        "narration_ar":"الشرايين التاجية شرايين صغيرة على سطح القلب. تنقل الدم الغني بالأكسجين إلى عضلة القلب كي تتمكن من الانقباض.",
    },
    {
        "scene_id":"edu-07", "scene_type":"organ_function", "title":{"en":"Internal anatomy","ar":"تشريح داخلي"},
        "on_screen_text":{"en":"Heart muscle and vessel network","ar":"عضلة القلب وشبكة الأوعية"}, "anatomical_targets":["heart","coronary_arteries","myocardium"],
        "patient_fact_ids":[], "medical_evidence_ids":["myocardial_infarction.function"],
        "narration_en":"A close anatomical view reveals the relationship between the muscular wall and the coronary network. Smooth blood flow is essential to deliver oxygen throughout the myocardium.",
        "narration_ar":"تكشف النظرة التشريحية المقربة العلاقة بين الجدار العضلي والشبكة التاجية. يعد تدفق الدم السلس ضروريًا لإيصال الأكسجين عبر عضلة القلب.",
    },
    {
        "scene_id":"edu-08", "scene_type":"disease_mechanism", "title":{"en":"General mechanism","ar":"الآلية العامة"},
        "on_screen_text":{"en":"Reduced coronary blood supply","ar":"انخفاض الإمداد الدموي التاجي"}, "anatomical_targets":["coronary_arteries","myocardium","heart"],
        "patient_fact_ids":[], "medical_evidence_ids":["myocardial_infarction.mechanism"],
        "narration_en":"A myocardial infarction involves reduced or interrupted blood supply to a part of the heart muscle. The following vessel animation is general education and does not claim this individual patient's exact anatomy.",
        "narration_ar":"يتضمن احتشاء عضلة القلب انخفاضًا أو انقطاعًا في إمداد الدم إلى جزء منها. الرسم التالي توضيح تعليمي عام ولا يدعي وصف تشريح هذا المريض بدقة.",
    },
    {
        "scene_id":"edu-09", "scene_type":"disease_mechanism", "title":{"en":"Coronary narrowing","ar":"تضيق الشريان التاجي"},
        "on_screen_text":{"en":"Illustrative narrowing","ar":"تضيق توضيحي"}, "anatomical_targets":["coronary_arteries","heart"],
        "patient_fact_ids":[], "medical_evidence_ids":["myocardial_infarction.mechanism"],
        "narration_en":"The illustration shows narrowing within a vessel. In a general mechanism, less open space can reduce flow and limit oxygen delivery. It is not a reconstruction of the report's patient-specific coronary findings.",
        "narration_ar":"يوضح الرسم تضيقًا داخل وعاء دموي. في الآلية العامة تقل مساحة التدفق فتقل كمية الأكسجين الواصل. وهو ليس إعادة بناء لنتائج شرايين هذا المريض الواردة في التقرير.",
    },
    {
        "scene_id":"edu-10", "scene_type":"disease_mechanism", "title":{"en":"Restricted blood flow","ar":"تقيد تدفق الدم"},
        "on_screen_text":{"en":"Cell movement slows beyond narrowing","ar":"تباطؤ حركة الخلايا بعد التضيق"}, "anatomical_targets":["bloodstream","coronary_arteries","heart"],
        "patient_fact_ids":[], "medical_evidence_ids":["myocardial_infarction.mechanism"],
        "narration_en":"Red blood cells demonstrate how circulation carries oxygen. In a narrowed vessel, this general animation shows reduced forward flow and the downstream region receiving less oxygenated blood.",
        "narration_ar":"توضح خلايا الدم الحمراء كيف تنقل الدورة الأكسجين. وفي وعاء ضيق يوضح الرسم العام تباطؤ الحركة الأمامية، ويكون الجزء الواقع خلف التضيق أقل إمدادًا بالدم المؤكسج.",
    },
    {
        "scene_id":"edu-11", "scene_type":"organ_function", "title":{"en":"Oxygen delivery","ar":"إيصال الأكسجين"},
        "on_screen_text":{"en":"Blood cells · vessel wall · cardiac muscle","ar":"خلايا الدم · جدار الوعاء · عضلة القلب"}, "anatomical_targets":["bloodstream","heart","myocardium"],
        "patient_fact_ids":[], "medical_evidence_ids":["myocardial_infarction.function"],
        "narration_en":"Blood carries oxygen through the circulation and releases it within tissues. The heart muscle depends on continuous oxygen supply to sustain contraction and pumping.",
        "narration_ar":"يحمل الدم الأكسجين عبر الدورة ويطلقه داخل الأنسجة. وتعتمد عضلة القلب على إمداد مستمر بالأكسجين للحفاظ على الانقباض والضخ.",
    },
    {
        "scene_id":"edu-12", "scene_type":"laboratory", "title":{"en":"Troponin I result","ar":"نتيجة التروبونين I"},
        "on_screen_text":{"en":"Troponin I 38 ng/L · reference 0–16 ng/L","ar":"التروبونين I 38 نانوغرام/لتر · المرجع 0–16"}, "anatomical_targets":["heart","myocardium"],
        "patient_fact_ids":["f11"], "medical_evidence_ids":["laboratory.troponin"],
        "narration_en":"The laboratory result in this fictional report was troponin I, 38 nanograms per liter. The stated reference interval was 0 to 16 nanograms per liter. This is exactly what the report records.",
        "narration_ar":"كانت نتيجة الفحص المختبري في هذا التقرير الخيالي للتروبونين I هي 38 نانوغرامًا لكل لتر. وكان المجال المرجعي المذكور من صفر إلى 16 نانوغرامًا لكل لتر. هذه هي النتيجة المسجلة في التقرير.",
    },
    {
        "scene_id":"edu-13", "scene_type":"laboratory", "title":{"en":"How troponin is explained","ar":"تفسير التروبونين"},
        "on_screen_text":{"en":"Heart-muscle protein · measured in blood","ar":"بروتين عضلة القلب · يُقاس في الدم"}, "anatomical_targets":["heart","myocardium","bloodstream"],
        "patient_fact_ids":["f11"], "medical_evidence_ids":["laboratory.troponin"],
        "narration_en":"Troponin is a protein found in heart muscle cells. The blood test measures troponin released into circulation. The result is interpreted by clinicians together with symptoms and other findings; this preview does not replace that assessment.",
        "narration_ar":"التروبونين بروتين يوجد في خلايا عضلة القلب. يقيس فحص الدم الكمية المنتقلة إلى الدم. يفسره الأطباء مع الأعراض والنتائج الأخرى، ولا يحل هذا العرض مكان التقييم السريري.",
    },
    {
        "scene_id":"edu-14", "scene_type":"follow_up", "title":{"en":"Educational summary","ar":"ملخص تعليمي"},
        "on_screen_text":{"en":"Body · heart · circulation · report result","ar":"الجسم · القلب · الدورة · نتيجة التقرير"}, "anatomical_targets":["heart","coronary_arteries","bloodstream"],
        "patient_fact_ids":["f1","f11"], "medical_evidence_ids":[],
        "narration_en":"In summary, the story followed the whole body to the heart, coronary supply, general narrowing mechanism, and the recorded troponin result. This was a fictional educational explanation and did not confirm or reconstruct patient-specific coronary damage.",
        "narration_ar":"في الخلاصة تابع العرض جسم الإنسان وصولًا إلى القلب وإمداده التاجي وآلية التضيق العامة ونتيجة التروبونين المسجلة. كان هذا شرحًا تعليميًا خياليًا ولم يؤكد أو يعيد بناء ضرر تاجي خاص بالمريض.",
    },
]


def read_json(path):
    return json.loads(path.read_text("utf-8"))


def main():
    start = time.perf_counter()
    source = read_json(SOURCE / "verified_facts.json")
    plan = {
        "schema_version": "1.0",
        "revision": source.get("revision", 0),
        "strategy": "extended_preview_fictional",
        "fallback_reason": None,
        "scenes": [],
    }
    for scene in deepcopy(SCENES):
        scene["duration_seconds"] = 8
        scene["camera_instructions"] = "focus_semantic_targets"
        scene["animation_instructions"] = "illustrate_verified_story"
        scene["source_references"] = []
        scene["comparison"] = None
        scene["review_status"] = "requires_review"
        plan["scenes"].append(scene)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MEDSTORY_TTS_PROVIDER", "azure")
    media = {}
    visual_plans = {}
    for lang in ("en", "ar"):
        voice.make(lang, plan=plan, out=OUTPUT)
        video.make(lang, plan=plan, out=OUTPUT, fictional=True, verified_facts=source)
        media[lang] = verify.checks(lang, out=OUTPUT, plan=plan, verified_facts=source)
        visual_plans[lang] = {
            scene["scene_id"]: plan_scene(scene, source).model_dump()
            for scene in plan["scenes"]
        }

    illustration_ids = sorted({
        asset_id
        for lang in visual_plans
        for visual in visual_plans[lang].values()
        for asset_id in visual["illustrations_by_shot"].values()
    })
    three_dimensional = sorted({
        asset_id
        for lang in visual_plans
        for visual in visual_plans[lang].values()
        for asset_id in visual["asset_ids"]
        if asset_id.startswith("bodyparts3d.") or asset_id.startswith("zanatomy.")
    })
    genuine_animation_ids = sorted({
        asset_id
        for lang in visual_plans
        for visual in visual_plans[lang].values()
        for asset_id in visual["animation_ids"]
        if asset_id in {
            "medstory.heartbeat",
            "medstory.cardiac-circulation",
            "medstory.blood-circulation",
            "medstory.vessel-obstruction",
        }
    })

    selected_assets = []
    registry = load_registry()
    selected_ids = sorted(set(illustration_ids) | set(three_dimensional) | set(genuine_animation_ids))
    for asset_id in selected_ids:
        asset = asset_by_id(asset_id)
        if asset is not None:
            selected_assets.append({
                "asset_id": asset.asset_id,
                "name": asset.asset_name,
                "license": asset.license,
                "license_url": asset.license_url,
                "attribution": asset.attribution,
                "source_url": asset.source_url,
                "media_type": asset.media_type,
                "local_path": asset.local_path,
            })

    elapsed = time.perf_counter() - start
    manifest = {
        "schema_version": "1.0",
        "status": "rendered_and_decoded",
        "fictional": True,
        "clinical_validation": False,
        "target_range_seconds": [90, 120],
        "scene_count": len(plan["scenes"]),
        "narration": {
            "provider_region": "germanywestcentral",
            "en_voice": "en-US-AvaMultilingualNeural",
            "ar_voice": "ar-SA-ZariyahNeural",
            "fallback_provider": "piper",
        },
        "visual_asset_selection": {
            "logic": "Deterministic verified-facts scene planning + licensed local registry lookup + scene-aware illustration rotation",
            "illustration_count": len(illustration_ids),
            "illustration_ids": illustration_ids,
            "three_dimensional_model_count": len(three_dimensional),
            "three_dimensional_model_ids": three_dimensional,
            "genuine_physiological_animation_count": len(genuine_animation_ids),
            "genuine_physiological_animation_ids": genuine_animation_ids,
        },
        "selected_assets": selected_assets,
        "rendering_seconds": round(elapsed, 2),
        "media": media,
        "remaining_limitations": [
            "No patient-specific coronary occlusion or lesion geometry is represented.",
            "The blood, obstruction, and cellular mechanisms remain educational procedural animations rather than clinician-reviewed patient data.",
            "Native Z-Anatomy motion clips were not used as disease physiology.",
            "Final medical and Arabic narration review remains pending.",
        ],
    }
    (OUTPUT / "extended_preview_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps({
        "output": str(OUTPUT),
        "en_duration": media["en"]["duration_seconds"],
        "ar_duration": media["ar"]["duration_seconds"],
        "scene_count": len(plan["scenes"]),
        "illustrations": len(illustration_ids),
        "three_dimensional_models": len(three_dimensional),
        "physiological_animations": len(genuine_animation_ids),
        "rendering_seconds": round(elapsed, 2),
    }, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
