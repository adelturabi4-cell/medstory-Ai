import json
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from medical_asset_registry import asset_by_id, load_groups, load_registry, search_assets
from scene_planner import animation_registry_audit,plan_scene


def load_case(name):
    folder = ROOT / "input" / "fixtures" / name
    return {
        key: json.loads((folder / f"{key}.json").read_text("utf-8"))
        for key in ("video_plan", "verified_facts")
    }


def test_registry_indexes_local_anatomy_and_reviewed_subsets():
    registry = load_registry()
    groups = load_groups()
    asset_ids = {asset.asset_id for asset in registry.assets}
    license_manifest = json.loads(
        (ROOT / "ASSET_LICENSE_MANIFEST.json").read_text("utf-8")
    )
    licensed_ids = {asset["asset_id"] for asset in license_manifest["assets"]}

    assert registry.asset_count > 1_000
    assert len(asset_ids) == registry.asset_count
    assert licensed_ids == asset_ids
    assert {
        "bodyparts3d.full_body",
        "bodyparts3d.heart",
        "bodyparts3d.brain",
        "bodyparts3d.pancreas",
        "bodyparts3d.kidneys",
        "bodyparts3d.vessels",
        "zanatomy.heart",
        "zanatomy.pancreas",
        "medstory.heartbeat",
        "medstory.kidney-filtration",
        "medstory.cellular-processes",
    } <= asset_ids
    assert any(asset_id.startswith("zbiomechanics.") for asset_id in asset_ids)
    assert groups["bodyparts3d.full_body"]["source_id"] == "bodyparts3d"
    assert all(
        group["commercial_use_compatible"]
        and group["license_status"] in {"verified", "project_generated"}
        for group in groups.values()
    )
    assert asset_by_id("zanatomy.heart").license == "CC BY-SA 4.0"
    assert any(asset.asset_id == "medstory.kidney-filtration" for asset in search_assets("nephron"))


def test_every_registered_process_animation_has_a_render_mapping_or_a_rejection_reason():
    registry = load_registry()
    report = animation_registry_audit()
    by_id = {item["asset_id"]: item for item in report}
    process_assets = {
        asset.asset_id for asset in registry.assets
        if asset.media_type == "animation"
        and asset.animation_kind not in {"camera_motion", "visual_effect"}
    }

    assert process_assets
    assert all(by_id[asset_id]["status"] == "available" for asset_id in process_assets)
    assert all(by_id[asset_id]["reason"] for asset_id in process_assets)
    assert by_id["medstory.camera-transition"]["status"] == "composition_only"
    assert by_id["medstory.organ-highlight"]["status"] == "composition_only"
    assert any(item["asset_id"] == "medstory.pancreas-orbit"
               and item["status"] == "available" for item in report)
    assert any(item["asset_id"] == "medstory.kidneys-orbit"
               and item["status"] == "available" for item in report)


def test_commons_illustrations_are_separate_licensed_files_and_topic_indexed():
    illustrations = [
        asset for asset in load_registry().assets
        if asset.media_type == "illustration"
    ]

    assert len(illustrations) >= 100
    assert len({asset.local_path for asset in illustrations}) == len(illustrations)
    for asset in illustrations:
        path = ROOT / asset.local_path
        assert asset.source_id == "wikimedia_commons"
        assert asset.license_status == "verified"
        assert asset.commercial_use_compatible
        assert asset.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_verified_condition_selects_local_anatomy_and_function_selects_animation():
    data = load_case("myocardial_infarction")
    scene = next(
        scene for scene in data["video_plan"]["scenes"]
        if scene["scene_type"] == "documented_condition"
    )

    visual = plan_scene(scene, data["verified_facts"])

    assert visual.focus == "heart"
    assert "bodyparts3d.full_body" not in visual.asset_ids
    assert "bodyparts3d.heart" in visual.asset_ids
    assert visual.shots == ["heart"]
    assert not visual.animation_ids
    assert not visual.illustrations_by_shot
    function = next(s for s in data["video_plan"]["scenes"] if s["scene_type"]=="organ_function")
    assert "medstory.heartbeat" in plan_scene(function,data["verified_facts"]).animation_ids
    assert visual.patient_specific_damage is False


def test_unmapped_scene_target_searches_the_local_registry():
    scene = {
        "scene_id": "aortic-valve",
        "scene_type": "organ_function",
        "patient_fact_ids": [],
        "anatomical_targets": ["aortic valve"],
        "medical_evidence_ids": [],
    }

    visual = plan_scene(scene, {"facts": []})

    assert visual.shots == ["organ"]
    assert visual.focus == "other"
    selected = visual.assets_by_shot["organ"]
    assert selected.startswith("bodyparts3d.")
    assert asset_by_id(selected).license_status == "verified"


def test_laboratory_only_story_does_not_select_diagnosis_anatomy():
    scene = {
        "scene_id": "lab-only",
        "scene_type": "laboratory",
        "patient_fact_ids": ["lab-1"],
        "anatomical_targets": ["myocardium"],
        "medical_evidence_ids": ["lab.troponin"],
    }
    facts = {
        "facts": [{
            "fact_id": "lab-1",
            "state": "verified",
            "assertion": "documented",
            "label": "laboratory",
            "measurement": {"name": "Troponin I", "value": "38", "unit": "ng/L"},
        }]
    }

    visual = plan_scene(scene, facts)

    assert visual.focus is None
    assert visual.shots == ["laboratory"]
    assert visual.laboratory_fact_ids == ["lab-1"]
    assert visual.laboratory_measurements == [{
        "fact_id": "lab-1",
        "name": "Troponin I",
        "value": "38",
        "unit": "ng/L",
        "reference_interval": None,
        "reference_unit": None,
    }]
    assert visual.patient_specific_damage is False


def test_lab_education_uses_test_relevant_anatomy_and_filtration_animation():
    scene = {
        "scene_id": "egfr-education",
        "scene_type": "lab_education",
        "patient_fact_ids": ["lab-1"],
        "anatomical_targets": ["kidneys"],
        "medical_evidence_ids": ["lab.egfr"],
    }
    facts = {
        "facts": [{
            "fact_id": "lab-1",
            "state": "verified",
            "label": "laboratory",
            "measurement": {"name": "eGFR", "value": "43", "unit": "mL/min"},
        }]
    }

    visual = plan_scene(scene, facts)

    assert visual.shots == ["kidneys", "filtration"]
    assert "medstory.kidney-filtration" in visual.animation_ids
    assert visual.procedural_animation_assets[0]["asset_id"] == "medstory.kidneys-orbit"
    assert not visual.fallback_used
    assert visual.patient_specific_damage is False


def test_patient_context_without_anatomy_uses_a_card_not_a_forced_body_visual():
    scene = {
        "scene_id": "reported-symptom",
        "scene_type": "symptom",
        "patient_fact_ids": ["symptom-1"],
        "anatomical_targets": [],
        "medical_evidence_ids": [],
    }

    visual = plan_scene(scene, {"facts": []})

    assert visual.shots == ["card"]
    assert "bodyparts3d.full_body" not in visual.asset_ids
    assert not visual.fallback_used


def test_verified_coronary_mechanism_selects_blood_flow_and_obstruction():
    scene = {
        "scene_id": "coronary-mechanism",
        "scene_type": "disease_mechanism",
        "patient_fact_ids": ["condition-1"],
        "anatomical_targets": ["heart", "coronary arteries", "bloodstream"],
        "medical_evidence_ids": ["coronary_artery_disease.definition",
                                 "coronary_artery_disease.mechanism"],
    }
    facts = {
        "facts": [{
            "fact_id": "condition-1",
            "state": "verified",
            "assertion": "documented",
            "condition_id": "coronary_artery_disease",
        }]
    }

    visual = plan_scene(scene, facts)

    assert visual.condition_ids == ["coronary_artery_disease"]
    assert {"heart", "coronary_vessels", "bloodstream"} <= set(visual.anatomical_targets)
    assert "medstory.vessel-obstruction" in visual.animation_ids
    assert "obstruction" in visual.shots
    assert any(item["asset_id"] == "medstory.vessel-obstruction"
               and item["status"] == "selected" for item in visual.selection_decisions)
    assert visual.patient_specific_damage is False


def test_same_condition_uses_each_report_lab_value_and_fact_id():
    first = load_case("myocardial_infarction")
    second_folder = ROOT / "cases" / "demo-042"
    second = {
        key: json.loads((second_folder / f"{key}.json").read_text("utf-8"))
        for key in ("video_plan", "verified_facts")
    }
    first_scene = next(
        scene for scene in first["video_plan"]["scenes"]
        if scene["scene_type"] == "laboratory" and "Troponin" in scene["title"]["en"]
    )
    second_scene = next(
        scene for scene in second["video_plan"]["scenes"]
        if scene["scene_type"] == "laboratory" and "Troponin" in scene["title"]["en"]
    )

    first_visual = plan_scene(first_scene, first["verified_facts"])
    second_visual = plan_scene(second_scene, second["verified_facts"])

    assert first_scene["on_screen_text"]["en"] != second_scene["on_screen_text"]["en"]
    assert first_scene["patient_fact_ids"] != second_scene["patient_fact_ids"]
    assert first_visual.focus is second_visual.focus is None
    assert first_visual.laboratory_fact_ids == first_scene["patient_fact_ids"]
    assert second_visual.laboratory_fact_ids == second_scene["patient_fact_ids"]


def test_concept_selection_excludes_obstruction_from_insulin_resistance():
    scene = {
        "scene_id": "insulin-resistance",
        "scene_type": "disease_mechanism",
        "patient_fact_ids": ["condition-1"],
        "anatomical_targets": ["pancreas", "cells"],
        "medical_evidence_ids": ["t2d.insulin-resistance"],
    }
    facts = {
        "facts": [{
            "fact_id": "condition-1",
            "state": "verified",
            "assertion": "documented",
            "condition_id": "t2d",
        }]
    }

    visual = plan_scene(scene, facts)

    assert "obstruction" not in visual.shots
    assert "medstory.vessel-obstruction" not in visual.animation_ids
    assert visual.patient_specific_damage is False


def test_illustrations_are_selected_only_by_anatomical_title():
    selected = {
        asset.asset_id
        for asset in load_registry().assets
        if asset.media_type == "illustration"
        and any(term in " ".join((asset.asset_name, *asset.synonyms)).casefold()
                for term in ("pancreas", "pancreatic"))
    }
    scene = {
        "scene_id": "pancreatic-function",
        "scene_type": "organ_function",
        "patient_fact_ids": [],
        "anatomical_targets": ["pancreas"],
        "medical_evidence_ids": [],
    }

    visual = plan_scene(scene, {"facts": []})

    assert set(visual.illustrations_by_shot.values()) <= selected
    assert all(
        "doctor" not in item["name"].casefold()
        and "hospital" not in item["name"].casefold()
        for item in visual.asset_selections
        if item["asset_id"] in visual.illustrations_by_shot.values()
    )
