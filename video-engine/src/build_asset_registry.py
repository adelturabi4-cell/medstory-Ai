"""Build the searchable registry and coverage reports from local licensed sources."""
import csv
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile

from prepare import A, ROOT


BODY_URL = "https://dbarchive.biosciencedbc.jp/en/bodyparts3d/"
BODY_LICENSE = "CC BY 4.0"
BODY_LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
BODY_ATTRIBUTION = "BodyParts3D, © The Database Center for Life Science, CC BY 4.0"
BODY_ARCHIVE_SHA256 = "1fba9424c85fafa28ccebf939fd4a6b36cce216f51ae5936f790b0419cccee11"

SYSTEM_PATTERNS = {
    "cardiovascular": r"\b(heart|cardiac|coronary|artery|arterial|vein|vascular|aorta|blood)\b",
    "nervous": r"\b(brain|cerebr|cerebell|neuron|nerve|neural|spinal cord|mening|optic)\b",
    "respiratory": r"\b(lung|pulmonary|bronch|trachea|alveol|respiratory|pleur)\b",
    "digestive": r"\b(pancrea|liver|hepatic|stomach|gastric|intestin|duoden|colon|esophag|gallbladder|digest)\b",
    "urinary": r"\b(kidney|renal|nephro|ureter|urinary|bladder|glomerul)\b",
    "endocrine": r"\b(pancrea|islet|thyroid|adrenal|pituitary|endocrine|insulin)\b",
    "skeletal": r"\b(bone|skelet|cartilage|vertebr|rib|joint|sacrum|skull)\b",
    "muscular": r"\b(muscle|muscular|myocard|tendon|fascia|myocyte)\b",
    "integumentary": r"\b(skin|derm|epiderm|hair|nail|cutaneous)\b",
    "reproductive": r"\b(uter|ovary|ovarian|testis|testicular|prostate|reproductive|placenta|penis|vagina)\b",
    "lymphatic": r"\b(lymph|spleen|thymus|tonsil|lymphatic)\b",
    "immune": r"\b(immune|lymphocyte|macrophage|leukocyte|white blood cell)\b",
    "cellular": r"\b(cell|cellular|erythrocyte|neutrophil|platelet|capillary)\b",
}

GROUP_DEFINITIONS = {
    "bodyparts3d.full_body": {
        "name": "Full-body transparent anatomy",
        "source_groups": ["skin", "thorax", "spine", "brain", "cerebral", "heart", "coronary", "lungs", "liver", "stomach", "small_intestine", "large_intestine", "pancreas", "right_kidney", "left_kidney", "bladder"],
        "systems": ["integumentary", "cardiovascular", "nervous", "respiratory", "digestive", "urinary", "skeletal"],
        "animations": ["medstory.organ-highlight", "medstory.camera-transition"],
        "camera": ["body-establish", "organ-target"],
        "relevance": "Whole-body establishing anatomy with transparent skin and selected internal organs; not patient imaging.",
    },
    "bodyparts3d.heart": {
        "name": "Heart and coronary vessels",
        "source_groups": ["heart", "coronary"],
        "systems": ["cardiovascular"],
        "animations": ["medstory.heartbeat", "medstory.cardiac-circulation"],
        "camera": ["heart-close", "coronary-close"],
        "relevance": "General cardiac and coronary anatomy; no patient-specific occlusion or tissue damage.",
    },
    "bodyparts3d.brain": {
        "name": "Brain and cerebral vessels",
        "source_groups": ["brain", "cerebral"],
        "systems": ["nervous", "cardiovascular"],
        "animations": ["medstory.cerebral-circulation"],
        "camera": ["brain-close", "cerebral-vessel-close"],
        "relevance": "General brain and cerebral vessel anatomy; does not depict an individual stroke lesion.",
    },
    "bodyparts3d.pancreas": {
        "name": "Pancreas and adjacent structures",
        "source_groups": ["pancreas", "duct", "duodenum"],
        "systems": ["digestive", "endocrine"],
        "animations": ["medstory.insulin-activity", "medstory.glucose-transport"],
        "camera": ["upper-abdomen-close"],
        "relevance": "General pancreatic anatomy; insulin and glucose visuals are educational schematics.",
    },
    "bodyparts3d.kidneys": {
        "name": "Both kidneys and renal structures",
        "source_groups": ["right_kidney", "left_kidney", "renal_r", "renal_l", "ureter_r", "ureter_l"],
        "systems": ["urinary", "cardiovascular"],
        "animations": ["medstory.kidney-filtration"],
        "camera": ["renal-close"],
        "relevance": "General renal anatomy; filtration animation is a schematic, not a patient-specific rate.",
    },
    "bodyparts3d.lungs": {
        "name": "Lungs",
        "source_groups": ["lungs"],
        "systems": ["respiratory"],
        "animations": ["medstory.breathing"],
        "camera": ["thorax-close"],
        "relevance": "General lung anatomy; breathing motion is an educational visualization.",
    },
    "bodyparts3d.liver": {
        "name": "Liver",
        "source_groups": ["liver"],
        "systems": ["digestive"],
        "animations": [],
        "camera": ["upper-abdomen-close"],
        "relevance": "General liver anatomy.",
    },
    "bodyparts3d.digestive": {
        "name": "Digestive organs",
        "source_groups": ["liver", "stomach", "duodenum", "small_intestine", "large_intestine", "pancreas"],
        "systems": ["digestive", "endocrine"],
        "animations": [],
        "camera": ["abdomen-close"],
        "relevance": "General digestive anatomy.",
    },
    "bodyparts3d.vessels": {
        "name": "Major blood vessels",
        "source_groups": ["aorta", "vena_cava", "renal_r", "renal_l", "coronary", "cerebral"],
        "systems": ["cardiovascular"],
        "animations": ["medstory.blood-circulation", "medstory.vessel-obstruction"],
        "camera": ["vascular-micro", "vessel-close"],
        "relevance": "General vessel anatomy; generic obstruction visuals are explicitly not patient-specific.",
    },
    "bodyparts3d.urinary": {
        "name": "Urinary tract",
        "source_groups": ["right_kidney", "left_kidney", "ureter_r", "ureter_l", "bladder"],
        "systems": ["urinary"],
        "animations": ["medstory.kidney-filtration"],
        "camera": ["renal-close", "abdomen-close"],
        "relevance": "General urinary anatomy.",
    },
    "bodyparts3d.skeletal": {
        "name": "Thorax and spine",
        "source_groups": ["thorax", "spine"],
        "systems": ["skeletal"],
        "animations": [],
        "camera": ["body-establish", "thorax-close"],
        "relevance": "General skeletal landmarks.",
    },
}

ANIMATION_ROWS = [
    ("medstory.heartbeat", "Cardiac contraction and relaxation", "cardiovascular", "heart", "src/anatomy.py#animate_cardiac_contraction", "Shape-key deformation of local heart meshes; educational motion, not a patient measurement", "anatomical_deformation"),
    ("medstory.cardiac-circulation", "Cardiac circulation", "cardiovascular", "heart", "frames/blood/", "Procedural red-cell flow schematic; not a 3D moving blood column", "schematic_physiology"),
    ("medstory.blood-circulation", "Blood circulation", "cardiovascular", "blood vessels", "frames/blood/", "Procedural vessel and red-cell schematic", "schematic_physiology"),
    ("medstory.breathing", "Breathing", "respiratory", "lungs", "src/anatomy.py#lungs", "Keyframed lung-mesh expansion with a separate camera orbit", "anatomical_deformation"),
    ("medstory.vessel-obstruction", "Generic vessel narrowing", "cardiovascular", "blood vessel", "frames/obstruction/", "Illustrative stenosis schematic; never represents patient imaging", "schematic_physiology"),
    ("medstory.glucose-transport", "Glucose transport", "endocrine", "bloodstream", "frames/glucose/", "Glucose and insulin symbols in a vessel schematic", "schematic_physiology"),
    ("medstory.insulin-activity", "Insulin activity", "endocrine", "pancreas", "frames/cellular/", "Illustrative insulin-receptor and glucose-transport sequence", "schematic_physiology"),
    ("medstory.kidney-filtration", "Kidney filtration", "urinary", "nephron", "frames/filtration/", "Procedural nephron and filtrate schematic", "schematic_physiology"),
    ("medstory.cerebral-circulation", "Cerebral circulation", "nervous", "cerebral arteries", "frames/blood/", "Generic blood-flow schematic paired with cerebral anatomy", "schematic_physiology"),
    ("medstory.cellular-processes", "Cellular glucose uptake", "cellular", "cells", "frames/cellular/", "Illustrative membrane transport schematic", "schematic_physiology"),
    ("medstory.organ-highlight", "Anatomical highlighting", "all", "body", "src/video.py#highlight", "Deterministic image-space emphasis from verified story targets", "visual_effect"),
    ("medstory.camera-transition", "Camera transition", "all", "body", "src/video.py#view", "Deterministic establishing-to-organ camera movement", "camera_motion"),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def systems_for(names):
    joined = " ".join(names).casefold()
    found = [system for system, pattern in SYSTEM_PATTERNS.items() if re.search(pattern, joined)]
    return found or ["other"]


def read_source_models():
    by_id = {}
    with (A / "elements.txt").open(encoding="utf-8", newline="") as stream:
        for concept_id, name, mesh_id in list(csv.reader(stream, delimiter="\t"))[1:]:
            by_id.setdefault(mesh_id, []).append((concept_id, name))
    with zipfile.ZipFile(A / "bodyparts.zip") as archive:
        if sha((A / "bodyparts.zip").read_bytes()) != BODY_ARCHIVE_SHA256:
            raise ValueError("BodyParts3D archive hash changed; refusing to index an unverified source")
        entries = {Path(item.filename).stem: item.filename for item in archive.infolist() if item.filename.lower().endswith(".obj")}
        records = {}
        for mesh_id, member in entries.items():
            if not re.fullmatch(r"FJ[0-9]+M?", mesh_id):
                continue
            payload = archive.read(member)
            mappings = by_id.get(mesh_id, [])
            names = list(dict.fromkeys(name for _, name in mappings)) or [mesh_id]
            concept_ids = sorted({concept for concept, _ in mappings})
            name = names[0]
            low=[float("inf")]*3
            high=[float("-inf")]*3
            for line in payload.splitlines():
                if not line.startswith(b"v "):
                    continue
                coordinates=line.split()
                if len(coordinates)<4:
                    continue
                for index in range(3):
                    value=float(coordinates[index+1])
                    low[index]=min(low[index],value)
                    high[index]=max(high[index],value)
            if not all(value != float("inf") for value in low):
                raise ValueError(f"BodyParts3D object contains no vertices: {mesh_id}")
            records[mesh_id] = {
                "asset_id": f"bodyparts3d.{mesh_id}",
                "asset_name": name,
                "synonyms": sorted(set(names + concept_ids)),
                "organ_systems": systems_for(names),
                "medical_relevance": f"Source anatomy model for {name}; general education only, not patient imaging.",
                "supported_animations": [],
                "file_format": "OBJ",
                "local_path": f"assets/bodyparts.zip#{member}",
                "camera_presets": ["organ-close"],
                "source_url": BODY_URL,
                "license": BODY_LICENSE,
                "license_url": BODY_LICENSE_URL,
                "attribution": BODY_ATTRIBUTION,
                "license_status": "verified",
                "medical_review_status": "anatomical_source_only_not_clinician_reviewed",
                "commercial_use_compatible": True,
                "sha256": sha(payload),
                "mesh_id": mesh_id,
                "archive_member": member,
                "concept_ids": concept_ids,
                "lo": low,
                "hi": high,
            }
    return records


def selected_mesh_groups(source_records):
    source_groups = {}
    for filename in ("meshes.json", "extra.json"):
        path = A / filename
        if path.exists():
            source_groups.update(json.loads(path.read_text("utf-8")))
    result = {}
    for group_id, definition in GROUP_DEFINITIONS.items():
        mesh_ids = []
        mesh_details = {}
        for source_group in definition["source_groups"]:
            for part in source_groups.get(source_group, []):
                mesh_id = part["id"]
                source_record = source_records.get(mesh_id)
                if source_record is None:
                    continue
                mesh_ids.append(mesh_id)
                mesh_details[mesh_id] = {
                    "id": mesh_id,
                    "archive_member": source_record["archive_member"],
                    "sha256": source_record["sha256"],
                    "lo": part.get("lo"),
                    "hi": part.get("hi"),
                }
        if not mesh_ids:
            continue
        result[group_id] = {
            "asset_id": group_id,
            "asset_name": definition["name"],
            "synonyms": [definition["name"], *definition["source_groups"]],
            "organ_systems": definition["systems"],
            "medical_relevance": definition["relevance"],
            "supported_animations": definition["animations"],
            "file_format": "OBJ collection",
            "local_path": "assets/medical_asset_groups.json#" + group_id,
            "camera_presets": definition["camera"],
            "source_url": BODY_URL,
            "license": BODY_LICENSE,
            "license_url": BODY_LICENSE_URL,
            "attribution": BODY_ATTRIBUTION,
            "license_status": "verified",
            "medical_review_status": "anatomical_source_only_not_clinician_reviewed",
            "commercial_use_compatible": True,
            "sha256": None,
            "meshes": [mesh_details[key] for key in dict.fromkeys(mesh_ids)],
            "source_id": "bodyparts3d",
        }
    for mesh_id, source_record in source_records.items():
        group_id=source_record["asset_id"]
        result[group_id]={
            "asset_id":source_record["asset_id"],
            "asset_name":source_record["asset_name"],
            "synonyms":source_record["synonyms"],
            "organ_systems":source_record["organ_systems"],
            "medical_relevance":source_record["medical_relevance"],
            "supported_animations":[],
            "file_format":"OBJ",
            "local_path":source_record["local_path"],
            "camera_presets":["organ-close"],
            "source_url":source_record["source_url"],
            "license":source_record["license"],
            "license_url":source_record["license_url"],
            "attribution":source_record["attribution"],
            "license_status":source_record["license_status"],
            "medical_review_status":source_record["medical_review_status"],
            "commercial_use_compatible":source_record["commercial_use_compatible"],
            "sha256":source_record["sha256"],
            "meshes":[{
                "id":mesh_id,
                "archive_member":source_record["archive_member"],
                "sha256":source_record["sha256"],
                "lo":source_record["lo"],
                "hi":source_record["hi"],
            }],
            "source_id":"bodyparts3d",
        }
    return result


def add_licensed_package_assets(records, groups):
    zmanifest = A / "z_anatomy" / "approved_organs.json"
    if zmanifest.is_file():
        manifest = json.loads(zmanifest.read_text("utf-8"))
        for collection, asset_id, group_id, system, animations in (
            ("Heart", "zanatomy.heart", "zanatomy.heart", "cardiovascular", ["medstory.heartbeat"]),
            ("Pancreas", "zanatomy.pancreas", "zanatomy.pancreas", "endocrine", ["medstory.insulin-activity"]),
        ):
            if not manifest.get("collection_objects", {}).get(collection):
                continue
            records[asset_id] = {
                "asset_id": asset_id,
                "asset_name": f"Z-Anatomy {collection}",
                "synonyms": [collection, "Z-Anatomy", "detailed " + collection.casefold()],
                "organ_systems": [system],
                "medical_relevance": "Detailed anatomical mesh for educational visualization; not patient imaging.",
                "supported_animations": animations,
                "file_format": "Blender collection",
                "local_path": f"assets/z_anatomy/approved_organs.blend#{collection}",
                "camera_presets": ["heart-close" if collection == "Heart" else "upper-abdomen-close"],
                "source_url": manifest["source_url"],
                "license": manifest["license"],
                "license_url": manifest["license_url"],
                "attribution": manifest["attribution"],
                "license_status": "verified",
                "medical_review_status": manifest["medical_review_status"],
                "commercial_use_compatible": True,
                "sha256": sha((A / "z_anatomy" / "approved_organs.blend").read_bytes()),
            }
            groups[group_id] = {
                "asset_id": asset_id,
                "asset_name": records[asset_id]["asset_name"],
                "synonyms": records[asset_id]["synonyms"],
                "organ_systems": [system],
                "medical_relevance": records[asset_id]["medical_relevance"],
                "supported_animations": animations,
                "file_format": "Blender collection",
                "local_path": records[asset_id]["local_path"],
                "camera_presets": records[asset_id]["camera_presets"],
                "source_url": manifest["source_url"],
                "license": manifest["license"],
                "license_url": manifest["license_url"],
                "attribution": manifest["attribution"],
                "license_status": "verified",
                "medical_review_status": manifest["medical_review_status"],
                "commercial_use_compatible": True,
                "sha256": records[asset_id]["sha256"],
                "source_id": "zanatomy",
                "collection": collection,
                "objects": manifest["collection_objects"][collection],
            }

    bmanifest = A / "biomechanics" / "reusable_library.json"
    if bmanifest.is_file():
        manifest = json.loads(bmanifest.read_text("utf-8"))
        for action in manifest["actions"]:
            slug = re.sub(r"[^a-z0-9]+", "-", action["name"].casefold()).strip("-")
            asset_id = "zbiomechanics." + slug
            records[asset_id] = {
                "asset_id": asset_id,
                "asset_name": "Z-Biomechanics " + action["name"],
                "synonyms": [action["name"], "biomechanics", "body movement"],
                "organ_systems": ["musculoskeletal"],
                "medical_relevance": action["medical_relevance"],
                "supported_animations": [action["name"]],
                "file_format": "Blender Action",
                "local_path": f"assets/biomechanics/reusable_library.blend#{action['name']}",
                "camera_presets": ["body-establish"],
                "source_url": manifest["source_url"],
                "license": manifest["license"],
                "license_url": manifest["license_url"],
                "attribution": manifest["attribution"],
                "license_status": "verified",
                "medical_review_status": manifest["medical_review_status"],
                "commercial_use_compatible": True,
                "sha256": sha((A / "biomechanics" / "reusable_library.blend").read_bytes()),
                "media_type": "animation_data",
                "animation_kind": "unassigned_native_action",
            }

    for asset_id, name, system, relevance, path, note, animation_kind in ANIMATION_ROWS:
        records[asset_id] = {
            "asset_id": asset_id,
            "asset_name": name,
            "synonyms": [name, asset_id.rsplit(".", 1)[-1]],
            "organ_systems": [system],
            "medical_relevance": relevance + " " + note + ".",
            "supported_animations": [asset_id],
            "file_format": "procedural Blender/PNG animation",
            "local_path": path,
            "camera_presets": ["illustrative-close"],
            "source_url": "local:MedStory-VideoEngine",
            "license": "Original project-generated visualization; project owner must confirm distribution terms",
            "license_url": "",
            "attribution": "MedStory AI project",
            "license_status": "project_generated",
            "medical_review_status": "educational_schematic_not_patient_specific",
            "commercial_use_compatible": True,
            "sha256": None,
            "media_type": "animation",
            "animation_kind": animation_kind,
        }


def add_commons_illustrations(records):
    manifest_path = A / "medical_illustrations.json"
    if not manifest_path.is_file():
        return
    manifest = json.loads(manifest_path.read_text("utf-8"))
    if manifest.get("schema_version") != "1.0":
        raise ValueError("Unsupported medical illustration manifest version")
    systems_by_topic = {
        "cardiovascular": ["cardiovascular"],
        "neurological": ["nervous", "cardiovascular"],
        "diabetes": ["endocrine", "cellular"],
        "renal": ["urinary", "cardiovascular"],
        "respiratory": ["respiratory"],
    }
    for item in manifest.get("assets", []):
        asset_id = item["asset_id"]
        path = ROOT / item["local_path"]
        if not path.is_file() or sha(path.read_bytes()) != item["sha256"]:
            raise ValueError(f"Medical illustration is missing or has changed: {asset_id}")
        if item.get("license_status") != "verified" or not item.get(
            "commercial_use_compatible"
        ):
            raise ValueError(f"Unverified or restricted medical illustration: {asset_id}")
        if asset_id in records:
            raise ValueError(f"Duplicate medical asset ID: {asset_id}")
        topic = item["topic"]
        records[asset_id] = {
            "asset_id": asset_id,
            "asset_name": item["asset_name"],
            "synonyms": item["synonyms"],
            "organ_systems": systems_by_topic[topic],
            "medical_relevance": (
                f"Educational {topic} medical illustration; not patient imaging "
                "and not evidence of patient-specific damage."
            ),
            "supported_animations": [],
            "file_format": "PNG medical illustration",
            "local_path": item["local_path"],
            "camera_presets": ["illustration-inset"],
            "source_url": item["source_url"],
            "license": item["license"],
            "license_url": item["license_url"],
            "attribution": item["attribution"],
            "license_status": "verified",
            "medical_review_status": "educational_illustration_not_clinician_reviewed",
            "commercial_use_compatible": True,
            "sha256": item["sha256"],
            "media_type": "illustration",
            "tags": item["tags"],
            "source_id": "wikimedia_commons",
            "animation_kind": "not_applicable",
        }


def write_reports(records, groups):
    systems = {}
    for record in records.values():
        for system in record["organ_systems"]:
            systems[system] = systems.get(system, 0) + 1
    bodyparts_models = sum(
        item["asset_id"].startswith("bodyparts3d.FJ") for item in records.values()
    )
    bodyparts_cached = len(list((ROOT / "assets" / "mesh").glob("*.obj")))
    full_body_meshes = len(groups.get("bodyparts3d.full_body", {}).get("meshes", []))
    zanatomy_manifest_path = A / "z_anatomy" / "approved_organs.json"
    zanatomy_manifest = (
        json.loads(zanatomy_manifest_path.read_text("utf-8"))
        if zanatomy_manifest_path.is_file()
        else {}
    )
    zanatomy_objects = sum(
        len(objects)
        for objects in zanatomy_manifest.get("collection_objects", {}).values()
    )
    biomechanics_manifest_path = A / "biomechanics" / "reusable_library.json"
    biomechanics_manifest = (
        json.loads(biomechanics_manifest_path.read_text("utf-8"))
        if biomechanics_manifest_path.is_file()
        else {"actions": []}
    )
    biomechanics_actions = biomechanics_manifest.get("actions", [])
    active_biomechanics_actions = sum(
        action.get("frame_end", 0) > action.get("frame_start", 0)
        for action in biomechanics_actions
    )
    commons_illustrations = [
        item
        for item in records.values()
        if item.get("source_id") == "wikimedia_commons"
        and item.get("media_type") == "illustration"
    ]
    commons_topic_counts = {
        topic: sum(topic in item.get("tags", []) for item in commons_illustrations)
        for topic in ("cardiovascular", "neurological", "diabetes", "renal", "respiratory")
    }
    coverage = {
        "cardiovascular": "covered by BodyParts3D heart, coronary vessels, major arteries/veins, and generic blood-flow loops",
        "nervous": "covered by BodyParts3D brain and cerebral vessel meshes; brain material from the Z-Anatomy package is excluded pending provenance review",
        "respiratory": "covered by BodyParts3D lung meshes; breathing motion is a local schematic animation",
        "digestive": "covered by BodyParts3D liver, stomach, pancreas, and intestinal meshes",
        "urinary": "covered by CC BY 4.0 BodyParts3D kidneys, ureters, bladder, plus a procedural nephron filtration schematic",
        "endocrine": "covered by pancreas mesh and original insulin/glucose/cellular schematics",
        "skeletal": "covered by BodyParts3D thorax and spine meshes",
        "muscular": "partially covered by cardiac muscle structures and Z-Biomechanics rig/action catalog",
        "integumentary": "covered by a BodyParts3D full-body skin surface; used semi-transparently",
        "reproductive": "catalog entries may be present in the indexed archive; no specialized scene template or validation",
        "lymphatic": "catalog entries may be present in the indexed archive; no specialized scene template or validation",
        "cellular": "original generic transport schematics cover insulin/glucose uptake; no patient-specific cell pathology",
    }
    lines = [
        "# Anatomical asset coverage",
        "",
        "Generated from the local BodyParts3D PART-OF 4.0 archive and selected user-provided Z-Anatomy/Z-Biomechanics assets.",
        "",
        f"- Independent BodyParts3D OBJ models indexed in source archive: {bodyparts_models}",
        f"- BodyParts3D OBJ files currently extracted to the local mesh cache: {bodyparts_cached}",
        f"- Full-body composite model groups: {1 if full_body_meshes else 0} ({full_body_meshes} component meshes)",
        f"- Additional Z-Anatomy mesh objects in selected Blender collections: {zanatomy_objects}",
        f"- Locally available anatomy geometry units: {bodyparts_cached + zanatomy_objects} ({bodyparts_cached} cached BodyParts3D OBJ files + {zanatomy_objects} selected Z-Anatomy mesh objects)",
        f"- Licensed anatomy groups: {sum(item.get('source_id') in ('bodyparts3d', 'zanatomy') for item in groups.values())}",
        f"- Independent locally cached medical illustration files: {len(commons_illustrations)}",
        f"- Verified third-party assets compatible with commercial use: {sum(item.get('license_status') == 'verified' and item.get('commercial_use_compatible') for item in records.values())}",
        f"- Project-generated assets requiring project-owner distribution confirmation: {sum(item.get('license_status') == 'project_generated' for item in records.values())}",
        f"- Anatomical deformation animation records: {sum(item.get('animation_kind') == 'anatomical_deformation' for item in records.values())}",
        f"- Procedural physiology schematic records: {sum(item.get('animation_kind') == 'schematic_physiology' for item in records.values())}",
        f"- Camera-motion records (not physiology): {sum(item.get('animation_kind') == 'camera_motion' for item in records.values())}",
        f"- Native Z-Biomechanics actions in one Blender library: {len(biomechanics_actions)} ({active_biomechanics_actions} with nonzero frame ranges; none assigned as disease physiology)",
        "- Z-Anatomy approved Blender library: 0 Action datablocks; 10 objects have animation-data references, not counted as action clips.",
        f"- Registered assets and animation records: {len(records)}",
        f"- Registry source snapshot: {date.today().isoformat()}",
        "",
        "## System coverage",
        "",
        "| System | Indexed model/asset records | Coverage status |",
        "|---|---:|---|",
    ]
    for system, description in coverage.items():
        lines.append(f"| {system} | {systems.get(system, 0)} | {description} |")
    lines.extend(
        [
            "",
            "Anatomical assets are educational references, not patient imaging or clinician-validated diagnoses. Rendering is restricted to selected local assets; the planner must use verified facts and the approved visual-knowledge dataset.",
            "",
            "## Performance strategy",
            "",
            "The BodyParts3D archive is indexed without unpacking all 1,258 models. The asset loader extracts and checksum-verifies only meshes selected for a scene. The Z-Anatomy export contains only the cleared heart and pancreas collections; source assets with non-commercial or unresolved third-party provenance are excluded. The Blender workstation target is a 6 GB RTX 4050; the current renderer uses bounded scene geometry and CPU Cycles, and does not load the full source atlas into each shot.",
        ]
    )
    (ROOT / "ASSET_COVERAGE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    missing = [
        "# Missing and restricted medical assets",
        "",
        "This report intentionally distinguishes missing material from generic educational schematics. Do not silently substitute a schematic for a medically reviewed 3D asset.",
        "",
        "## Not currently present as verified, reusable 3D assets",
        "",
        "- Detailed capillary-network model and a clinically reviewed blood-cell interaction animation.",
        "- Clinician-reviewed neuron and pancreatic-islet/cell 3D models.",
        "- High-resolution, mesh-based nephron/cross-section asset; the current nephron is a labeled procedural schematic.",
        "- Clinician-reviewed, anatomically deforming disease-mechanism animations for coronary obstruction, cerebral ischemia, insulin signaling, and diabetic cellular dysfunction; current explanations are generic schematics.",
        "- Authenticated Sketchfab downloads. The official download endpoint is account/token gated; no credentials were available or requested because the local library already covers the MVP anatomy.",
        f"- No Wikimedia Commons 3D meshes are integrated; {len(commons_illustrations)} independently cached, license-verified illustrations are indexed ({', '.join(f'{topic}={count}' for topic, count in commons_topic_counts.items())}).",
        "",
        "## Excluded pending licensing/provenance review",
        "",
        "- Z-Anatomy kidney reference model (identified CC BY-NC 4.0): excluded from commercial-compatible rendering; kidneys use BodyParts3D CC BY 4.0.",
        "- Z-Anatomy inner-ear reference model (identified CC BY-NC-SA 4.0): excluded.",
        "- Z-Anatomy brain/white-matter-derived content with unresolved third-party provenance: excluded; brain assets use BodyParts3D.",
        "- Any asset whose individual provenance or license cannot be verified is not selectable in the production registry.",
        "",
        "## Clinical and media limits",
        "",
        "- No patient-specific damaged anatomy is included. Generic mechanism animations must be visibly labeled as illustrative and must never be described as the patient's imaging.",
        "- Wikimedia Commons illustration files are indexed independently from 3D anatomy. Each image is attributed in the registry and selected only as a supporting reference panel.",
        "- Animation kind distinguishes mesh deformation, schematic physiology, camera motion, and unassigned Blender action data; a camera move is not counted as a physiological animation.",
        "- Servier Medical Art was not downloaded by automation because its current site terms prohibit automated access/downloads; any direct acquisition requires a permitted non-automated route or written authorization.",
        "- Asset metadata is source-derived and not a substitute for clinician review. Existing Arabic Piper voice redistribution rights remain unresolved; generated Arabic media is private review only.",
        "- No Sketchfab or external cloud TTS API was integrated. No patient report or private medical information is sent to asset or speech providers.",
    ]
    (ROOT / "ASSET_MISSING.md").write_text("\n".join(missing) + "\n", encoding="utf-8")


def build():
    records = read_source_models()
    groups = selected_mesh_groups(records)
    add_licensed_package_assets(records, groups)
    add_commons_illustrations(records)
    indexed_asset_ids = {item["asset_id"] for item in records.values()}
    for group_id, group in groups.items():
        if group["asset_id"] in indexed_asset_ids:
            continue
        records[group_id] = {
            key: group[key]
            for key in (
                "asset_id", "asset_name", "synonyms", "organ_systems", "medical_relevance",
                "supported_animations", "file_format", "local_path", "camera_presets", "source_url",
                "license", "license_url", "attribution", "license_status",
                "medical_review_status", "commercial_use_compatible", "sha256",
            )
        }
        indexed_asset_ids.add(group["asset_id"])
    ordered = sorted(records.values(), key=lambda item: item["asset_id"])
    write_json(
        A / "medical_asset_registry.json",
        {
            "schema_version": "1.0",
            "generated_at_source_version": date.today().isoformat(),
            "asset_count": len(ordered),
            "assets": ordered,
        },
    )
    write_json(A / "medical_asset_groups.json", {"schema_version": "1.0", "groups": groups})
    license_manifest = {
        "schema_version": "1.0",
        "generated_on": date.today().isoformat(),
        "assets": [
            {
                key: item[key]
                for key in (
                    "asset_id", "asset_name", "source_url", "license", "license_url",
                    "attribution", "license_status", "commercial_use_compatible",
                    "medical_review_status", "local_path", "sha256",
                )
            }
            for item in ordered
        ],
        "excluded_assets": [
            {
                "name": "Z-Anatomy kidney reference model",
                "reason": "CC BY-NC restriction; excluded from commercial-compatible rendering",
            },
            {
                "name": "Z-Anatomy inner-ear content",
                "reason": "CC BY-NC-SA restriction; excluded from commercial-compatible rendering",
            },
            {
                "name": "Z-Anatomy brain/white-matter-derived content",
                "reason": "Third-party provenance not cleared; excluded from rendering",
            },
        ],
        "distribution_notice": (
            "Project-generated illustrations are locally authored visualizations, not a "
            "third-party license grant. Confirm project ownership/distribution terms before "
            "external release. Arabic Piper voice redistribution rights remain unresolved."
        ),
    }
    write_json(ROOT / "ASSET_LICENSE_MANIFEST.json", license_manifest)
    write_reports(records, groups)
    print(f"Indexed {len(ordered)} assets and {len(groups)} selectable groups")


if __name__ == "__main__":
    build()
