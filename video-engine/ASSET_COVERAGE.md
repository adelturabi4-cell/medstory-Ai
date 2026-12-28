# Anatomical asset coverage

Generated from the local BodyParts3D PART-OF 4.0 archive and selected user-provided Z-Anatomy/Z-Biomechanics assets.

- Independent BodyParts3D OBJ models indexed in source archive: 1258
- BodyParts3D OBJ files currently extracted to the local mesh cache: 669
- Full-body composite model groups: 1 (654 component meshes)
- Additional Z-Anatomy mesh objects in selected Blender collections: 19
- Locally available anatomy geometry units: 688 (669 cached BodyParts3D OBJ files + 19 selected Z-Anatomy mesh objects)
- Licensed anatomy groups: 1271
- Independent locally cached medical illustration files: 100
- Verified third-party assets compatible with commercial use: 1393
- Project-generated assets requiring project-owner distribution confirmation: 12
- Anatomical deformation animation records: 2
- Procedural physiology schematic records: 8
- Camera-motion records (not physiology): 1
- Native Z-Biomechanics actions in one Blender library: 22 (13 with nonzero frame ranges; none assigned as disease physiology)
- Z-Anatomy approved Blender library: 0 Action datablocks; 10 objects have animation-data references, not counted as action clips.
- Registered assets and animation records: 1405
- Registry source snapshot: 2026-12-28

## System coverage

| System | Indexed model/asset records | Coverage status |
|---|---:|---|
| cardiovascular | 724 | covered by BodyParts3D heart, coronary vessels, major arteries/veins, and generic blood-flow loops |
| nervous | 83 | covered by BodyParts3D brain and cerebral vessel meshes; brain material from the Z-Anatomy package is excluded pending provenance review |
| respiratory | 310 | covered by BodyParts3D lung meshes; breathing motion is a local schematic animation |
| digestive | 77 | covered by BodyParts3D liver, stomach, pancreas, and intestinal meshes |
| urinary | 39 | covered by CC BY 4.0 BodyParts3D kidneys, ureters, bladder, plus a procedural nephron filtration schematic |
| endocrine | 39 | covered by pancreas mesh and original insulin/glucose/cellular schematics |
| skeletal | 124 | covered by BodyParts3D thorax and spine meshes |
| muscular | 13 | partially covered by cardiac muscle structures and Z-Biomechanics rig/action catalog |
| integumentary | 3 | covered by a BodyParts3D full-body skin surface; used semi-transparently |
| reproductive | 5 | catalog entries may be present in the indexed archive; no specialized scene template or validation |
| lymphatic | 2 | catalog entries may be present in the indexed archive; no specialized scene template or validation |
| cellular | 26 | original generic transport schematics cover insulin/glucose uptake; no patient-specific cell pathology |

Anatomical assets are educational references, not patient imaging or clinician-validated diagnoses. Rendering is restricted to selected local assets; the planner must use verified facts and the approved visual-knowledge dataset.

## Performance strategy

The BodyParts3D archive is indexed without unpacking all 1,258 models. The asset loader extracts and checksum-verifies only meshes selected for a scene. The Z-Anatomy export contains only the cleared heart and pancreas collections; source assets with non-commercial or unresolved third-party provenance are excluded. The Blender workstation target is a 6 GB RTX 4050; the current renderer uses bounded scene geometry and CPU Cycles, and does not load the full source atlas into each shot.
