# Asset and voice provenance

**Distribution status** — the new fictional videos are available for private local review. The Arabic training-data terms do not establish public distribution rights. Do not treat this review as a license grant or a clinical endorsement.

The generated [per-asset license and attribution manifest](ASSET_LICENSE_MANIFEST.json) lists provenance, license, attribution, compatibility and review status for every registry record, plus the intentionally excluded source material.

## BodyParts3D

BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International. [Database terms](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html) · [License notice](https://dbarchive.biosciencedbc.jp/update_histories/180) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The official PART-OF 4.0 archive is cached at assets/bodyparts.zip. Its SHA-256 is 1fba9424c85fafa28ccebf939fd4a6b36cce216f51ae5936f790b0419cccee11. The archive contains older header comments. The current archive notice identifies CC BY 4.0 as the effective license. The selected geometry indexes and per-mesh hashes are in assets/meshes.json and assets/extra.json. The latter contains FMA7088 heart, FMA50801 brain, coronary and cerebral vessels. The renderer selected parts, scaled them, added materials, lighting and camera movements, and combined them with narration and labels. The body, pancreas and kidney shots remain available for appropriate stories. The heart and brain are new Blender stills with animated framing.

The vessel and nephron sequences are original schematic illustrations. Their geometry and color do not represent a particular patient's condition. The biconcave cell profile follows the published Evans–Fung shape. The nephron animation illustrates filtration without claiming a patient-specific rate. [Cell shape reference](https://jontallen.ece.illinois.edu/uploads/498-NS.S21/EvansSkalak78-ocr.pdf#page=180) · [NIDDK kidney physiology](https://www.niddk.nih.gov/health-information/kidney-disease/kidneys-how-they-work).

## Z-Anatomy and Z-Biomechanics

The user-provided official package is retained as source material. The export is restricted to the Z-Anatomy `Heart` and `Pancreas` collections and the Z-Biomechanics rigs/actions. Both are attributed to Z-Anatomy under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Adapted or redistributed exports must retain attribution, identify changes, and comply with the share-alike requirement. Per-export object/action inventories and checksums are recorded alongside the local assets.

Z-Biomechanics actions are general movement data, not validated disease or symptom animations; they are catalogued for review and are not attached to patient-specific stories. The selected Z-Anatomy pancreas is available under the share-alike terms. The exported 18-part Z-Anatomy heart subset is retained and attributed but is not used for the heart close-up because it renders as an incomplete assembly; the preview uses the complete BodyParts3D heart/coronary group instead. The Z-Anatomy kidney reference model (CC BY-NC), inner-ear content (CC BY-NC-SA), and brain/white-matter content with unresolved third-party provenance are excluded. Kidney and brain visuals use the separately licensed BodyParts3D collection.

## Illustrations via Wikimedia Commons

The acquired illustration set is discovered from relevant Wikimedia Commons categories through the official MediaWiki API. Each selected file is admitted only after its per-file `imageinfo.extmetadata` license permits commercial reuse (CC BY, CC BY-SA, CC0, or public domain); noncommercial and no-derivatives files are excluded. The acquisition manifest records the Commons file page, original file URL, creator/credit, exact license, local SHA-256, and rasterized copy dimensions. Files are resized for an inset reference panel; they are supporting illustrations, not replacements for the central 3D anatomy. Their attribution is shown with the inset and retained in the output manifest.

- The older OpenStax coronary and heart-flow images remain separately inventoried as described in the existing manifests.
- Per-file Commons records and checksums are in `assets/medical_illustrations.json`; the cached raster copies are under `assets/medical_illustrations/commons/`.

Servier Medical Art's current [terms of use](https://smart.servier.com/terms-of-use/) license its images under CC BY 4.0, but also prohibit automated site access and downloads. No assets were fetched from Servier's site by a scraper. Images hosted by Wikimedia Commons are governed by their own per-file licenses and are credited to the original creator/source recorded there. Sketchfab downloads remain unavailable without authenticated API access; no Sketchfab credentials or patient information were sent externally. Asset search at video-generation time is local-only.

## Speech and software

[English LJSpeech model card](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/ljspeech/medium/MODEL_CARD) identifies the public-domain [LJ Speech dataset](https://keithito.com/LJ-Speech-Dataset/). The [Piper voices repository](https://huggingface.co/rhasspy/piper-voices) declares MIT.

[Arabic Kareem medium](https://huggingface.co/rhasspy/piper-voices/blob/main/ar/ar_JO/kareem/medium/MODEL_CARD) points to [AliMokhammad/arabicttstrain](https://github.com/AliMokhammad/arabicttstrain) for license terms. The GitHub repository metadata returned a null license and the root and dataset listings did not contain a license file. The model card mentions a CC0 base voice. That does not establish consent or redistribution rights for the Arabic recordings. Obtain explicit permission or replace the voice with one whose terms cover the intended release. The local service does not distribute any model weights or source recordings.

Piper TTS is GPL-3.0. Blender and the installed FFmpeg builds are used locally. No runtime binaries are included in media responses. The Windows Arial fonts are used for rasterized text only. Do not redistribute the font files. [Piper](https://github.com/OHF-Voice/piper1-gpl) · [Blender](https://www.blender.org/about/license/) · [FFmpeg](https://ffmpeg.org/legal.html).

No cloud TTS provider was called. Natural-voice comparisons with ElevenLabs, Azure Neural Speech, Google Cloud Text-to-Speech, or Amazon Polly require credentials and explicit authorization for external processing; only fictional sample text may be sent without separate patient-data authorization.

The frozen educational evidence is linked per card in each manifest. Its text is reproduced only as part of the existing reviewed story. Clinical review, Arabic pronunciation review and full visual review remain separate from automated media checks.
