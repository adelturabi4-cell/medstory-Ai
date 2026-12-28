"""Export reviewed subsets of the user-provided Blender anatomy archives."""
import json
import sys
from pathlib import Path

import bpy


def arguments():
    values = sys.argv[sys.argv.index("--") + 1 :]
    if len(values) != 3:
        raise SystemExit(
            "Usage: blender -b source.blend --disable-autoexec "
            "--python tools/export_anatomy_library.py -- anatomy|biomechanics output.blend manifest.json"
        )
    return values


def descendants(root):
    found = {root}
    for child in root.children:
        found.update(descendants(child))
    return found


def remove_unselected(keep_objects, keep_collections, link_roots):
    for obj in list(bpy.data.objects):
        if obj not in keep_objects:
            bpy.data.objects.remove(obj, do_unlink=True)
    for collection in list(bpy.data.collections):
        if collection not in keep_collections:
            bpy.data.collections.remove(collection, do_unlink=True)
    for scene in bpy.data.scenes:
        for collection in link_roots:
            if collection.name not in scene.collection.children:
                scene.collection.children.link(collection)
    for text in list(bpy.data.texts):
        bpy.data.texts.remove(text)
    for datablocks in (
        bpy.data.meshes,
        bpy.data.curves,
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.materials,
        bpy.data.images,
    ):
        for block in list(datablocks):
            if block.users == 0:
                datablocks.remove(block)


def export_anatomy(destination, manifest_path):
    allowed = ("Heart", "Pancreas")
    roots = {collection.name: collection for collection in bpy.data.collections}
    missing = [name for name in allowed if name not in roots]
    if missing:
        raise RuntimeError(f"Required collections missing from Z-Anatomy: {missing}")
    selected_collections = set()
    for name in allowed:
        selected_collections.update(descendants(roots[name]))
    selected_objects = {
        obj for collection in selected_collections for obj in collection.objects
    }
    pancreas_meshes = [
        obj for obj in bpy.data.objects
        if obj.name == "Pancreas" and obj.type == "MESH" and len(obj.data.vertices) > 100
    ]
    if pancreas_meshes:
        for obj in pancreas_meshes:
            if obj.name not in roots["Pancreas"].objects:
                roots["Pancreas"].objects.link(obj)
            selected_objects.add(obj)
    if not selected_objects:
        raise RuntimeError("Selected Z-Anatomy collections contain no objects")
    collection_objects = {
        name: sorted(
            obj.name for collection in descendants(roots[name]) for obj in collection.objects
        )
        for name in allowed
    }
    missing_objects = [name for name, objects in collection_objects.items() if not objects]
    if missing_objects:
        raise RuntimeError(f"Selected Z-Anatomy collections contain no objects: {missing_objects}")
    names = sorted(obj.name for obj in selected_objects)
    remove_unselected(
        selected_objects,
        selected_collections,
        [roots[name] for name in allowed],
    )
    for collection in selected_collections:
        collection.hide_render = False
    for obj in selected_objects:
        if obj.type == "MESH":
            obj.hide_render = False
    destination.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(destination))
    manifest = {
        "schema_version": "1.0",
        "source": "Z-Anatomy user-provided package",
        "source_url": "https://www.z-anatomy.com/",
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "attribution": "Z-Anatomy - The libre 3D atlas of anatomy - CC-BY-SA 4.0",
        "collections": list(allowed),
        "collection_objects": collection_objects,
        "object_count": len(names),
        "objects": names,
        "excluded_collections": [
            "Kidney (contains an identified CC BY-NC reference model)",
            "Inner ear (contains an identified CC BY-NC-SA reference model)",
            "Brain/white-matter-derived content (third-party provenance not cleared for this export)",
        ],
        "medical_review_status": "anatomical source; clinician review required",
        "commercial_use_compatible": True,
        "share_alike_required": True,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def export_biomechanics(destination, manifest_path):
    actions = list(bpy.data.actions)
    rigs = [obj for obj in bpy.data.objects if obj.type == "ARMATURE"]
    if not actions or not rigs:
        raise RuntimeError("No animation actions or armatures found in Z-Biomechanics")
    for action in actions:
        action.use_fake_user = True
    rig_names = sorted(obj.name for obj in rigs)
    for obj in list(bpy.data.objects):
        if obj not in rigs:
            bpy.data.objects.remove(obj, do_unlink=True)
    for collection in list(bpy.data.collections):
        bpy.data.collections.remove(collection, do_unlink=True)
    library = bpy.data.collections.new("MedStory Reusable Biomechanics")
    bpy.context.scene.collection.children.link(library)
    for rig in rigs:
        library.objects.link(rig)
    action_rows = []
    for action in actions:
        action_rows.append(
            {
                "name": action.name,
                "frame_start": float(action.frame_range[0]),
                "frame_end": float(action.frame_range[1]),
                "rigs": [],
                "rig_compatibility": "review_required",
                "medical_relevance": "general biomechanics only; not evidence of a patient symptom",
            }
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(destination))
    manifest = {
        "schema_version": "1.0",
        "source": "Z-Biomechanics user-provided package",
        "source_url": "https://www.z-anatomy.com/",
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "attribution": "Z-Biomechanics - Z-Anatomy - CC-BY-SA 4.0",
        "rigs": rig_names,
        "action_count": len(action_rows),
        "actions": action_rows,
        "medical_review_status": "general movement only; not clinician-reviewed for disease depiction",
        "commercial_use_compatible": True,
        "share_alike_required": True,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main():
    mode, output, manifest = arguments()
    destination = Path(output).resolve()
    manifest_path = Path(manifest).resolve()
    if mode == "anatomy":
        export_anatomy(destination, manifest_path)
    elif mode == "biomechanics":
        export_biomechanics(destination, manifest_path)
    else:
        raise SystemExit(f"Unsupported export mode: {mode}")


if __name__ == "__main__":
    main()
