"""Deterministic, evidence-gated choreography backed by the local asset registry."""
from functools import lru_cache
from hashlib import sha256
import json
import os
import sys
from pathlib import Path
import re
from typing import Literal
from zipfile import BadZipFile, ZipFile

from pydantic import BaseModel, ConfigDict, Field

from medical_asset_registry import asset_by_id, load_groups, load_registry, search_assets


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.getenv("MEDSTORY_MEDICAL_ROOT") or str(ROOT.parent / "medical-ai"))
from medstory.body_map import scene_pain
KNOWLEDGE_PATH = ROOT / "assets" / "medical_visual_knowledge.json"

Shot = Literal[
    "pain_map", "body", "heart", "coronary", "brain", "pancreas", "kidneys", "blood",
    "glucose", "filtration", "card", "lungs", "liver", "digestive", "urinary",
    "skeletal", "cellular", "obstruction", "organ", "illustration", "laboratory",
]
Focus = Literal[
    "heart", "brain", "pancreas", "kidneys", "bloodstream", "lungs", "liver",
    "digestive_system", "cells", "urinary_system", "skeletal", "other",
]
ACCEPTED_STATES = {"verified", "corrected"}
ANIMATION_SHOTS = {
    "medstory.heartbeat": "heart",
    "medstory.cardiac-circulation": "blood",
    "medstory.blood-circulation": "blood",
    "medstory.breathing": "lungs",
    "medstory.vessel-obstruction": "obstruction",
    "medstory.glucose-transport": "glucose",
    "medstory.insulin-activity": "cellular",
    "medstory.kidney-filtration": "filtration",
    "medstory.cerebral-circulation": "blood",
    "medstory.cellular-processes": "cellular",
}


class VisualPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0"] = "1.0"
    scene_id: str = Field(min_length=1)
    scene_type: str = Field(min_length=1)
    pain_regions: list[str] = Field(default_factory=list)
    condition_ids: list[str] = Field(default_factory=list)
    anatomical_targets: list[str] = Field(default_factory=list)
    biological_processes: list[str] = Field(default_factory=list)
    educational_objective: str = Field(min_length=1)
    shots: list[Shot] = Field(min_length=1, max_length=8)
    focus: Focus | None = None
    camera_moves: list[Literal["establish", "push_in", "pan", "orbit", "hold"]] = Field(
        min_length=1, max_length=8
    )
    camera_presets: list[str] = Field(default_factory=list)
    animations: list[Literal[
        "highlight", "blood_flow", "glucose_flow", "filtration", "heartbeat",
        "breathing", "insulin_activity", "vascular_obstruction", "cellular_transport", "none",
    ]] = Field(min_length=1, max_length=8)
    animation_ids: list[str] = Field(default_factory=list)
    procedural_animation_assets: list[dict] = Field(default_factory=list)
    asset_ids: list[str] = Field(default_factory=list)
    assets_by_shot: dict[str, str] = Field(default_factory=dict)
    illustrations_by_shot: dict[str, str] = Field(default_factory=dict)
    laboratory_fact_ids: list[str] = Field(default_factory=list)
    laboratory_measurements: list[dict] = Field(default_factory=list)
    asset_selections: list[dict] = Field(default_factory=list)
    selection_decisions: list[dict] = Field(default_factory=list)
    patient_specific_damage: Literal[False] = False
    fallback_used: bool = False
    fallback_reason: str | None = None
    source_fact_ids: list[str]
    medical_evidence_ids: list[str]


@lru_cache(maxsize=1)
def _knowledge() -> dict:
    data = json.loads(KNOWLEDGE_PATH.read_text("utf-8"))
    if data.get("schema_version") != "1.0":
        raise ValueError("Unsupported medical visual knowledge version")
    return data


@lru_cache(maxsize=1)
def animation_registry_audit() -> list[dict]:
    """Expose every registered animation and why it is or is not a scene candidate."""
    records = []
    for asset in load_registry().assets:
        if asset.media_type not in {"animation", "animation_data"}:
            continue
        if asset.media_type == "animation_data":
            status = "rejected"
            reason = "Unassigned native action has no reviewed concept mapping; it cannot safely be selected automatically."
        elif asset.asset_id in {"medstory.camera-transition", "medstory.organ-highlight"}:
            status = "composition_only"
            reason = "This registered effect is applied by the compositor, not selected as a biological-process scene."
        elif asset.asset_id not in ANIMATION_SHOTS:
            status = "rejected"
            reason = "No verified renderer mapping exists for this registered animation."
        elif not _asset_is_selectable(asset.asset_id):
            status = "rejected"
            reason = "The animation is not licensed and approved for local rendering."
        elif (render_reason := _animation_renderability_reason(asset.asset_id)):
            status = "rejected"
            reason = render_reason
        else:
            status = "available"
            reason = f"Mapped to render shot '{ANIMATION_SHOTS[asset.asset_id]}' with validated local frames and eligible for evidence-gated scene selection."
        records.append({
            "asset_id": asset.asset_id,
            "name": asset.asset_name,
            "kind": asset.animation_kind,
            "organ_systems": asset.organ_systems,
            "supported_animations": asset.supported_animations,
            "status": status,
            "reason": reason,
        })
    for asset_id, asset in _knowledge().get("procedural_anatomy_sequences", {}).items():
        frames = sorted((ROOT / asset["local_path"]).glob("f*.png"))
        available = len(frames) >= 72 and _asset_is_selectable(asset["source_asset_id"])
        records.append({
            "asset_id": asset_id,
            "name": asset["shot"].replace("_", " ").title() + " anatomical motion",
            "kind": asset["animation_kind"],
            "organ_systems": asset["target_key"],
            "supported_animations": [],
            "status": "available" if available else "rejected",
            "reason": asset["purpose"] if available else "The selected source anatomy or minimum 72-frame local motion sequence is unavailable.",
        })
    return records


def _normalize(value: str) -> str:
    return re.sub(r"[\s_-]+", " ", value.casefold()).strip()


def _accepted_facts(scene: dict, verified_facts: dict | None) -> list[dict]:
    if not verified_facts:
        return []
    scene_fact_ids = set(scene.get("patient_fact_ids", []))
    return [
        fact for fact in verified_facts.get("facts", [])
        if fact.get("fact_id") in scene_fact_ids
        and fact.get("state") in ACCEPTED_STATES
        and (
            fact.get("assertion") == "documented"
            or (
                fact.get("label") in {"laboratory", "lab"}
                and isinstance(fact.get("measurement"), dict)
            )
        )
    ]


def _verified_conditions(scene: dict, verified_facts: dict | None) -> list[str]:
    playbooks = _knowledge()["condition_playbooks"]
    conditions = []
    for fact in _accepted_facts(scene, verified_facts):
        condition_id = fact.get("condition_id")
        if condition_id in playbooks and condition_id not in conditions:
            conditions.append(condition_id)
    return conditions


def _match_target(value: str) -> tuple[str, dict] | None:
    targets = _knowledge()["target_catalog"]
    normalized = _normalize(value)
    matches = []
    for key, target in targets.items():
        for alias in target["aliases"]:
            alias_normalized = _normalize(alias)
            if normalized == alias_normalized:
                return key, target
            if alias_normalized and re.search(r"\b"+re.escape(alias_normalized)+r"\b", normalized):
                matches.append((len(alias_normalized), key, target))
    if matches:
        _, key, target = max(matches, key=lambda item: item[0])
        return key, target
    return None


def _search_anatomical_target(value: str) -> tuple[str, dict] | None:
    normalized = _normalize(value)
    query_tokens = set(re.findall(r"[a-z0-9]+", normalized))
    if not any(len(token) >= 3 for token in query_tokens):
        return None
    groups = load_groups()
    candidates = []
    for asset in search_assets(value, licensed_only=True, limit=100):
        group = groups.get(asset.asset_id)
        if (
            group is None
            or group.get("source_id") != "bodyparts3d"
            or len(group.get("meshes", [])) != 1
        ):
            continue
        labels = [asset.asset_name, *asset.synonyms]
        normalized_labels = {_normalize(label) for label in labels}
        label_tokens = {
            token
            for label in normalized_labels
            for token in re.findall(r"[a-z0-9]+", label)
        }
        if not query_tokens <= label_tokens:
            continue
        score = (
            normalized in normalized_labels,
            len(query_tokens & label_tokens),
            -abs(len(query_tokens) - len(label_tokens)),
        )
        candidates.append((score, asset))
    if not candidates:
        return None
    _, asset = max(candidates, key=lambda item: item[0])
    return asset.asset_id, {
        "asset_group_id": asset.asset_id,
        "focus": "other",
        "camera_preset": asset.camera_presets[0] if asset.camera_presets else "organ-close",
        "animation_ids": asset.supported_animations,
        "shot": "organ",
    }


def _asset_is_selectable(asset_id: str) -> bool:
    asset = asset_by_id(asset_id)
    if asset is None or not asset.commercial_use_compatible:
        return False
    if asset.license_status not in {"verified", "project_generated"}:
        return False
    group = load_groups().get(asset_id)
    return group is None or group.get("license_status") in {"verified", "project_generated"}


def _animation_renderability_reason(animation_id: str) -> str | None:
    shot = ANIMATION_SHOTS.get(animation_id)
    if shot is None:
        return "No verified renderer mapping exists for this registered animation."

    def has_sequence(name: str) -> bool:
        return len(list((ROOT / "frames" / name).glob("f*.png"))) >= 72

    def has_clips(name: str) -> bool:
        for variant in (0, 1):
            path = ROOT / "assets" / "asset_render_cache" / "library-v4" / f"{name}-{variant}.zip"
            if not path.is_file():
                return False
            try:
                with ZipFile(path) as archive:
                    if len(archive.namelist()) < 24:
                        return False
            except (BadZipFile, OSError):
                return False
        return True

    if shot == "blood":
        if animation_id == "medstory.cardiac-circulation":
            ready = has_clips("coronary")
        elif animation_id == "medstory.cerebral-circulation":
            ready = has_clips("cerebral")
        else:
            ready = has_sequence("blood")
    elif shot in {"cellular", "filtration"}:
        ready = has_clips(shot)
    elif animation_id == "medstory.insulin-activity":
        ready = has_clips("cellular") and has_sequence("glucose")
    else:
        ready = has_sequence(shot)
    if ready:
        return None
    return (
        f"The renderer has no complete local frame sequence or clip for '{shot}'; "
        "video jobs do not generate missing Blender assets at runtime."
    )


@lru_cache(maxsize=256)
def _verified_illustration(asset_id: str, modified_ns: int) -> bool:
    del modified_ns
    asset = asset_by_id(asset_id)
    if asset is None or not asset.sha256:
        return False
    path = ROOT / asset.local_path
    return path.is_file() and sha256(path.read_bytes()).hexdigest() == asset.sha256


ILLUSTRATION_CONCEPTS = {
    "heart": ("heart chambers and valves", "anatomy of the heart", "heart diagram"),
    "coronary": ("coronary artery", "coronary vessel", "coronary circulation"),
    "brain": ("brain", "cerebral", "ischemic stroke"),
    "pancreas": ("pancreas45x", "pancreatic histology"),
    "kidneys": ("kidney nephron", "glomerulus and tubule"),
    "lungs": ("lung", "pulmonary", "alveol"),
    "blood": ("blood circulation", "blood flow", "blood vessel", "capillary"),
    "glucose": ("glucose transport", "glucose uptake", "blood glucose"),
    "filtration": ("nephron", "glomerul", "renal filtration", "kidney tubule"),
    "cellular": ("insulin receptor", "glucose transport", "glucose uptake", "glut4"),
    "obstruction": ("vessel stenosis", "arterial stenosis", "coronary narrowing", "atherosclero"),
}
ILLUSTRATION_NEGATIVE_CONTEXT = (
    "ceremony", "inauguration", "factory", "production", "manufacturing", "plant visit",
    "doctor", "physician", "patient", "hospital", "clinic", "nurse", "staff", "portrait",
    "transplant", "embryonic", "morphogenesis", "machine", "algorithm", "tamil",
    "german", "kidney nephron es", "animals", "stl", ".ogv", "diagnostic",
)


def _select_illustration(shot: str, scene_id: str = "") -> str | None:
    concepts = ILLUSTRATION_CONCEPTS.get(shot)
    if not concepts:
        return None
    candidates = []
    for asset in load_registry().assets:
        if (
            asset.media_type != "illustration"
            or not asset.commercial_use_compatible
            or asset.license_status != "verified"
            or asset.source_id != "wikimedia_commons"
            or not asset.sha256
        ):
            continue
        searchable = asset.asset_name.casefold()
        if any(term in searchable for term in ILLUSTRATION_NEGATIVE_CONTEXT):
            continue
        matching_concepts = [term for term in concepts if term in searchable]
        if matching_concepts:
            candidates.append((max(map(len, matching_concepts)), asset.asset_id))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (
        -item[0],
        sha256(f"{scene_id}|{shot}|{item[1]}".encode("utf-8")).hexdigest(),
    ))
    selected = candidates[0][1]
    asset = asset_by_id(selected)
    path = ROOT / asset.local_path
    modified_ns = path.stat().st_mtime_ns if path.is_file() else 0
    if not _verified_illustration(selected, modified_ns):
        raise ValueError(f"Selected medical illustration is missing or changed: {selected}")
    return selected


def _target_specs(
    scene: dict, conditions: list[str], decisions: list[dict] | None = None
) -> list[tuple[str, dict]]:
    knowledge = _knowledge()
    values = []
    if scene.get("scene_type") == "documented_condition":
        for condition_id in conditions:
            values.extend(
                knowledge["condition_playbooks"][condition_id]["anatomical_targets"][:1]
            )
    else:
        values.extend(scene.get("anatomical_targets", []))
    result = []
    seen = set()
    for value in values:
        match = _match_target(value.replace('_',' ')) or _search_anatomical_target(value)
        if not match:
            if decisions is not None:
                decisions.append({
                    "candidate": value,
                    "status": "rejected",
                    "reason": "No validated anatomical target or licensed registry asset matched this reviewed concept.",
                })
            continue
        if match[0] in seen:
            if decisions is not None:
                decisions.append({
                    "candidate": value,
                    "asset_id": match[1]["asset_group_id"],
                    "status": "rejected",
                    "reason": "This concept resolves to an anatomical asset already selected for the scene.",
                })
            continue
        if match[1].get("shot") == "organ" and any(
            target.get("shot") == "organ" for _, target in result
        ):
            if decisions is not None:
                decisions.append({
                    "candidate": value,
                    "asset_id": match[1]["asset_group_id"],
                    "status": "rejected",
                    "reason": "The scene already has a distinct generic-organ detail shot; the additional one would be redundant.",
                })
            continue
        result.append(match)
        seen.add(match[0])
    return result


def _animation_style(animation_id: str) -> str:
    return {
        "medstory.heartbeat": "heartbeat",
        "medstory.cardiac-circulation": "blood_flow",
        "medstory.blood-circulation": "blood_flow",
        "medstory.breathing": "breathing",
        "medstory.vessel-obstruction": "vascular_obstruction",
        "medstory.glucose-transport": "glucose_flow",
        "medstory.insulin-activity": "insulin_activity",
        "medstory.kidney-filtration": "filtration",
        "medstory.cerebral-circulation": "blood_flow",
        "medstory.cellular-processes": "cellular_transport",
    }.get(animation_id, "none")


def _target_animation_ids(targets: list[tuple[str, dict]]) -> list[str]:
    result = []
    for _, target in targets:
        for animation_id in target["animation_ids"]:
            if animation_id not in result:
                result.append(animation_id)
    return result


def plan_scene(scene: dict, verified_facts: dict | None = None) -> VisualPlan:
    """Select licensed visual references; patient damage and narration are never inferred."""
    scene_type = scene.get("scene_type", "")
    accepted_facts = _accepted_facts(scene, verified_facts)
    conditions = _verified_conditions(scene, verified_facts)
    pain = scene_pain(accepted_facts) if scene_type == "symptom" else []
    is_laboratory = scene_type == "laboratory"
    selection_decisions: list[dict] = []
    targets = [] if is_laboratory else _target_specs(scene, conditions, selection_decisions)
    educational_scene = scene_type in {"organ_function", "disease_mechanism", "lab_education"}
    has_measurements = is_laboratory and any(
        fact.get("label") in {"laboratory", "lab"} and isinstance(fact.get("measurement"), dict)
        for fact in accepted_facts
    )
    shots: list[str] = (
        ["pain_map"] if pain
        else ["laboratory"] if has_measurements
        else ["card"] if is_laboratory
        else ["card"] if not educational_scene and scene_type != "documented_condition"
        else []
    )
    asset_ids: list[str] = []
    camera_presets: list[str] = ["body-establish"] if "body" in shots else []
    assets_by_shot: dict[str, str] = {}
    illustrations_by_shot: dict[str, str] = {}
    selection_reasons: dict[str, str] = {}
    focus: str | None = None
    keys = {key for key, _ in targets}
    overview = scene_type == "documented_condition"
    for key, target in targets:
        selected = target["asset_group_id"]
        if key == "pancreas":
            selected = "bodyparts3d.pancreas"
        if key == "bloodstream" and "cells" in keys:
            selection_decisions.append({
                "candidate": key,
                "asset_id": selected,
                "status": "rejected",
                "reason": "The cellular scene already visualizes glucose movement; a second bloodstream anatomy shot would be redundant.",
            })
            continue
        if not _asset_is_selectable(selected):
            selection_decisions.append({
                "candidate": key,
                "asset_id": selected,
                "status": "rejected",
                "reason": "The matching registry asset is missing, unlicensed, or not approved for this render.",
            })
            continue
        if focus is None:
            focus = target["focus"]
        shot = target["shot"] if "shot" in target else {
            "heart": "heart",
            "coronary_vessels": "coronary",
            "brain": "brain",
            "cerebral_vessels": "brain",
            "pancreas": "pancreas",
            "kidneys": "kidneys",
            "lungs": "lungs",
            "liver": "organ",
            "digestive_system": "organ",
            "bloodstream": "blood",
            "cells": "cellular",
        }.get(key, "organ")
        if shot not in shots:
            shots.append(shot)
        if shot == "organ":
            assets_by_shot[shot] = selected
        asset_ids.append(selected)
        selection_reasons[selected] = f"Registry anatomy group matched the narrated target: {key}."
        selection_decisions.append({
            "candidate": key,
            "asset_id": selected,
            "status": "selected",
            "reason": selection_reasons[selected],
        })
        if target["camera_preset"] not in camera_presets:
            camera_presets.append(target["camera_preset"])

    animation_ids = []
    evidence_conditions = list(dict.fromkeys(
        [evidence_id.split(".", 1)[0] for evidence_id in scene.get("medical_evidence_ids", [])
         if evidence_id.split(".", 1)[0] in _knowledge()["condition_playbooks"]]
    ))
    animation_conditions = list(dict.fromkeys([*conditions, *evidence_conditions]))
    if educational_scene:
        animation_targets = [(key,target) for key,target in targets
                             if key!="bloodstream" or "cells" not in keys]
        target_animations = _target_animation_ids(animation_targets)
        if (scene_type == "disease_mechanism" and "cerebral_vessels" in keys
                and "ischemic_stroke.mechanism" in scene.get("medical_evidence_ids", [])):
            target_animations.append("medstory.vessel-obstruction")
        candidates = list(target_animations)
        if animation_conditions:
            allowed_key = (
                "mechanism_animation_ids" if scene_type == "disease_mechanism"
                else "normal_function_animation_ids"
            )
            allowed = {
                animation_id
                for condition_id in animation_conditions
                for animation_id in _knowledge()["condition_playbooks"][condition_id][allowed_key]
            }
            for animation_id in candidates:
                if animation_id not in allowed:
                    selection_decisions.append({
                        "candidate": animation_id,
                        "asset_id": animation_id,
                        "status": "rejected",
                        "reason": f"Not approved for this scene type by the reviewed evidence playbook: {', '.join(animation_conditions)}.",
                    })
            target_animations = [animation_id for animation_id in candidates if animation_id in allowed]
        else:
            for animation_id in candidates:
                if animation_id == "medstory.vessel-obstruction":
                    selection_decisions.append({
                        "candidate": animation_id,
                        "asset_id": animation_id,
                        "status": "rejected",
                        "reason": "A vessel-obstruction mechanism requires a matching reviewed condition playbook.",
                    })
            target_animations = [item for item in candidates if item != "medstory.vessel-obstruction"]
        for animation_id in target_animations:
            asset = asset_by_id(animation_id)
            if animation_id not in ANIMATION_SHOTS or asset is None or asset.media_type != "animation":
                selection_decisions.append({
                    "candidate": animation_id,
                    "asset_id": animation_id,
                    "status": "rejected",
                    "reason": "The registry animation has no verified renderer mapping.",
                })
                continue
            if not _asset_is_selectable(animation_id):
                selection_decisions.append({
                    "candidate": animation_id,
                    "asset_id": animation_id,
                    "status": "rejected",
                    "reason": "The animation is missing, unlicensed, or not approved for this render.",
                })
                continue
            if render_reason := _animation_renderability_reason(animation_id):
                selection_decisions.append({
                    "candidate": animation_id,
                    "asset_id": animation_id,
                    "status": "rejected",
                    "reason": render_reason,
                })
                continue
            animation_ids.append(animation_id)
    animation_ids = list(dict.fromkeys(animation_ids))
    for animation_id in animation_ids:
        animation_shot = ANIMATION_SHOTS.get(animation_id)
        if animation_id == "medstory.insulin-activity" and "pancreas" in keys and "cells" not in keys:
            animation_shot = "glucose"
        if animation_shot and animation_shot not in shots:
            shots.append(animation_shot)
        if animation_id not in asset_ids:
            asset_ids.append(animation_id)
        selection_reasons[animation_id] = (
            f"Animation is supported by this scene's anatomical target and medical evidence: "
            f"{', '.join(scene.get('medical_evidence_ids', [])) or scene_type}."
        )
        selection_decisions.append({
            "candidate": animation_id,
            "asset_id": animation_id,
            "status": "selected",
            "reason": selection_reasons[animation_id],
        })
        if animation_shot == "organ":
            assets_by_shot[animation_shot] = animation_id

    fallback_used = educational_scene and not animation_ids
    fallback_reason = (
        "No validated scene-specific process animation was available; use the selected anatomy or a reviewed illustration only."
        if fallback_used and asset_ids else None
    )
    if not shots and not is_laboratory:
        shots = ["card"]
        focus = None
        fallback_used = educational_scene
        if fallback_used:
            fallback_reason = "No validated scene-specific anatomy or animation was available; a report card avoids implying unsupported anatomy."
    illustration_id = None
    if scene_type in {"organ_function", "lab_education"} and "pancreas" in shots and "cellular" not in shots:
        illustration_id = _select_illustration("pancreas", scene.get("scene_id", "scene"))
    elif scene_type in {"organ_function", "lab_education"} and not animation_ids:
        illustration_id = next(
            (
                selected
                for shot in shots
                if (selected := _select_illustration(shot, scene.get("scene_id", "scene")))
            ),
            None,
        )
    if illustration_id and len(shots) < 8:
        illustrations_by_shot["illustration"] = illustration_id
        shots.insert(1, "illustration")
        asset_ids.append(illustration_id)
        selection_reasons[illustration_id] = (
            "Selected because the indexed title matches this exact anatomical concept; "
            "irrelevant people/facility imagery is excluded."
        )
        selection_decisions.append({
            "candidate": illustration_id,
            "asset_id": illustration_id,
            "status": "selected",
            "reason": selection_reasons[illustration_id],
        })
    if educational_scene and len(shots) > 1:
        sequence = []
        for _, target in targets:
            sequence.extend(target.get("visual_sequence", []))
        order = {shot: index for index, shot in enumerate(sequence)}
        if "illustration" in shots and sequence:
            order["illustration"] = order.get(sequence[0], 0) + .5
        original_order = {shot: index for index, shot in enumerate(shots)}
        shots.sort(key=lambda shot: (order.get(shot, len(order)), original_order[shot]))
    procedural_animation_assets = []
    if educational_scene:
        for asset_id, asset in _knowledge().get("procedural_anatomy_sequences", {}).items():
            # The partial pancreas sequence crops the tail. Use the full cached organ views.
            if asset["shot"] == "pancreas" or asset["target_key"] not in keys or asset["shot"] not in shots:
                continue
            frames = sorted((ROOT / asset["local_path"]).glob("f*.png"))
            if len(frames) < 72 or not _asset_is_selectable(asset["source_asset_id"]):
                selection_decisions.append({
                    "candidate": asset_id,
                    "asset_id": asset_id,
                    "status": "rejected",
                    "reason": "The source anatomy is not approved or the local motion sequence has fewer than 72 frames.",
                })
                continue
            selected_motion = {
                "asset_id": asset_id,
                "shot": asset["shot"],
                "local_path": asset["local_path"],
                "animation_kind": asset["animation_kind"],
                "purpose": asset["purpose"],
                "source_asset_id": asset["source_asset_id"],
                "medical_review_status": asset["medical_review_status"],
                "frame_count": len(frames),
            }
            procedural_animation_assets.append(selected_motion)
            selection_decisions.append({
                "candidate": asset_id,
                "asset_id": asset_id,
                "status": "selected",
                "reason": asset["purpose"],
            })
    if procedural_animation_assets:
        fallback_used = False
        fallback_reason = None
    if len(shots) > 8:
        shots = shots[:8]
    styles = list(dict.fromkeys(_animation_style(item) for item in animation_ids))
    if not styles:
        styles = ["highlight"] if pain or (overview and focus) else ["none"]
    elif "none" in styles and len(styles) > 1:
        styles.remove("none")
    lab_ids = [
        fact["fact_id"] for fact in accepted_facts
        if fact.get("label") in {"laboratory", "lab"} or fact.get("measurement")
    ]
    lab_measurements = [
        {
            "fact_id": fact["fact_id"],
            "name": fact["measurement"].get("name", fact.get("text", "Laboratory result")),
            "value": fact["measurement"].get("value"),
            "unit": fact["measurement"].get("unit"),
            "reference_interval": fact["measurement"].get("reference_interval"),
            "reference_unit": fact["measurement"].get("reference_unit"),
        }
        for fact in accepted_facts
        if fact.get("label") in {"laboratory", "lab"}
        and isinstance(fact.get("measurement"), dict)
    ]
    asset_selections = []
    for asset_id in dict.fromkeys(asset_ids):
        asset = asset_by_id(asset_id)
        if asset is None:
            raise ValueError(f"Planner selected an asset missing from the registry: {asset_id}")
        is_illustration = asset.media_type == "illustration"
        relevance_method = (
            "concept-title allowlist plus negative-context filter"
            if is_illustration else "anatomical target or supported animation registry match"
        )
        asset_selections.append({
            "asset_id": asset.asset_id,
            "name": asset.asset_name,
            "organ_systems": asset.organ_systems,
            "concept_tags": list(dict.fromkeys([*asset.concept_ids, *asset.tags])),
            "reason": selection_reasons.get(asset_id, "Selected from the validated local medical asset registry."),
            "license": asset.license,
            "license_status": asset.license_status,
            "commercial_use_compatible": asset.commercial_use_compatible,
            "visual_relevance_validation": {
                "validated": True,
                "method": relevance_method,
                "clinical_review": asset.medical_review_status,
            },
        })
    camera_moves = ["establish"]
    if len(shots) > 1:
        camera_moves.append("push_in")
    camera_moves.extend("pan" for _ in shots[2:])
    return VisualPlan.model_validate(
        {
            "scene_id": scene.get("scene_id", "scene"),
            "scene_type": scene_type or "unknown",
            "condition_ids": conditions,
            "pain_regions": pain,
            "anatomical_targets": [key for key, _ in targets],
            "biological_processes": animation_ids,
            "educational_objective": {
                "organ_function": "Explain a normal biological function using the selected anatomy and cited evidence.",
                "disease_mechanism": "Explain a general evidence-supported mechanism; it is not patient-specific imaging.",
                "lab_education": "Explain what a reported test measures using relevant anatomy without inferring a diagnosis.",
                "documented_condition": "Orient to anatomy relevant to the documented condition without implying patient-specific damage.",
                "laboratory": "Present only verified laboratory values and report-supplied reference information.",
            }.get(scene_type, "Present verified report information without inferring anatomy or disease."),
            "shots": shots,
            "focus": focus,
            "camera_moves": camera_moves,
            "camera_presets": camera_presets,
            "animations": styles[:8],
            "animation_ids": animation_ids,
            "procedural_animation_assets": procedural_animation_assets,
            "asset_ids": list(dict.fromkeys(asset_ids)),
            "assets_by_shot": assets_by_shot,
            "illustrations_by_shot": illustrations_by_shot,
            "laboratory_measurements": lab_measurements,
            "asset_selections": asset_selections,
            "selection_decisions": selection_decisions,
            "laboratory_fact_ids": lab_ids,
            "fallback_used": fallback_used,
            "fallback_reason": fallback_reason,
            "source_fact_ids": [fact["fact_id"] for fact in accepted_facts],
            "medical_evidence_ids": list(scene.get("medical_evidence_ids", [])),
        }
    )
