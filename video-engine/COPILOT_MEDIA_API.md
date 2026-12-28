# MedStory VideoEngine · Copilot integration

The private media service runs on http://127.0.0.1:8014. It consumes a reviewed publication and produces MP4 files without training or modifying the medical AI. The frozen AI is on port 8012. Qwen on 8013 is not required for rendering.

## Contract

- [Live OpenAPI snapshot](media-openapi.json)
- [Standalone request schema](generation.schema.json) with nested scene, fact and source-review definitions
- [Complete fictional request](cases/demo-042/request.json) and [original PDF](cases/demo-042/report.pdf)
- [Actual manifest](jobs/78bbf393be3c066b18be332a01f48859/manifest.json)
- [Asset terms and attribution](ASSET_LICENSES.md)

| Method | Path | Result |
|---|---|---|
| GET | /health | 200 with service status |
| POST | /v1/jobs | 202 with job ID and current status |
| GET | /v1/jobs/{job_id} | 200 with queued, running, ready or failed |
| GET | /v1/jobs/{job_id}/manifest | 200 after verification, 409 while unavailable |
| GET | /v1/jobs/{job_id}/media/{path} | 200 for an allowed artifact, 206 with a byte range |

Use an authenticated backend on the same host. Do not publish the service directly to the internet. It is a loopback prototype with opaque job capabilities and a local job directory. It does not provide user management, authentication, encryption at rest or automatic retention cleanup. Keep private files and identifiers out of logs. Only expose a user’s own job through the platform. Serve the approved media through an authenticated same-origin proxy that preserves Range headers. Do not expose arbitrary filesystem access or forward the Qwen port.

## Submission

Send an application/json body with Content-Length and a maximum of 2 MB. The four fields are video_plan, verified_facts, source and optional languages. Languages must be unique, selected from en and ar. Omitting languages generates both. The request accepts up to 64 deterministic scenes. Use the exact request example to replay the fictional experiment. It uses the actual published bilingual story, verified snapshot, source texts and simulated review log. Do not replay the fictional review on patient sources.

For a live case, submit the following from the backend.

1. Retrieve the current source-reviewed session using GET /v1/fact-reviews/{review_id} on port 8012.
2. Get the accepted facts from GET /v1/verified-facts/{review_id}. Obtain the deterministic plan from POST /v1/fact-reviews/{review_id}/publication with the current revision. Use the data objects, not response envelopes. The review must still exist when the media job is submitted.
3. Set source.fictional to false. Set source.source_id from review.report.source_id and source.sha256 from the source references. Supply source.pages as ordered objects with page and text only. Supply source.source_review as the most recent explicit confirmation with revision, complete true, source_checked true and pages. Include source.decisions as the actual final review history decisions in order. For edited transcriptions use the new accepted snapshot and the current post-edit history.
4. Submit the complete body. The service repeats the publication check for live cases, checks the exact page anchors, and replays the frozen deterministic story against the accepted facts in a separate read-only process. A draft with altered wording, a mismatched revision or an incomplete source review fails with 422. The fictional path verifies the supplied simulated source audit and does not access a live review. It is for testing only.
5. Poll the status URL every 2–3 seconds. Abort polling on failed. A ready state includes manifest_url. The manifest is written only after the requested outputs pass verification. A full queue returns 429. Use one server process with one render worker. Four tasks can be admitted including the active job. An interrupted job is reported as failed after restart. Resubmit deliberately.

From the video workspace, run the complete example using PowerShell.

    curl.exe -H "Content-Type: application/json" --data-binary "@cases/demo-042/request.json" http://127.0.0.1:8014/v1/jobs

    curl.exe http://127.0.0.1:8014/v1/jobs/78bbf393be3c066b18be332a01f48859

    curl.exe http://127.0.0.1:8014/v1/jobs/78bbf393be3c066b18be332a01f48859/manifest

Substitute the newly returned job ID to inspect a new run. The example ID above identifies the completed test.

## Backend example

    const api = 'http://127.0.0.1:8014';
    const submit = await fetch(api + '/v1/jobs', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({video_plan, verified_facts, source, languages: ['en', 'ar']})
    });
    if (submit.status !== 202) throw Error('Media request rejected');
    const job = await submit.json();
    const status = await fetch(api + '/v1/jobs/' + job.job_id).then(r => r.json());
    if (status.state === 'ready') {
      const m = await fetch(api + status.manifest_url).then(r => r.json());
      const track = m.media.ar;
      const videoPath = m.media_base + track.video.path;
      // Bind videoPath to the authenticated platform proxy, not to a public host.
    }

The manifest contains media.en and/or media.ar, media_base, total_generation_seconds, scene_count, accepted_fact_count, evidence, attribution and illustration credits. Its additive `visual_planner` field lists the planner version, selected asset IDs and per-asset source, license, attribution and review status, along with animation IDs, camera presets and safety limits. Each language includes video, audio, transcript, subtitles.srt, subtitles.vtt, timing, pronunciation, ffprobe and scenes. Paths are relative to media_base. File descriptors include bytes and SHA-256. Each scene lists exact narration, display text, separate start/end timestamps, semantic anatomy, source references, evidence IDs, chosen visuals and scene audio. End frames are exclusive. Never reuse the English timeline for Arabic.

The MP4s already include burned-in captions and a selectable subtitle track. Avoid duplicate overlays. Expose the transcript and downloadable WebVTT separately. The dynamic service outputs 720p H.264 video with 24 fps and AAC mono 48 kHz audio. Use a client-side language selector preserving scene_id and fractional progress in that scene. Keep the attribution and review reminders visible. Clinical source reports are excluded from public media paths.

## Hybrid renderer

The deterministic Medical Visual Scene Planner runs after the frozen publication and Verified Facts Gateway. It selects only targets supported by verified report facts or published general-education scenes. It first uses the reviewed visual-knowledge map, then searches the local, license-filtered registry for a matching individual BodyParts3D structure when a target is not mapped; it never substitutes an unrelated asset when no match is available. The body-establishing view uses BodyParts3D with semi-transparent skin. The heart close-up uses the complete 83-mesh BodyParts3D heart/coronary group; the exported Z-Anatomy heart subset is retained in the library but withheld from this shot because its source collection renders as an incomplete assembly. The selected Z-Anatomy pancreas, plus BodyParts3D brain/kidney views, remain available. The camera moves from the body toward the selected organ. Reusable heartbeat, breathing, circulation, glucose-transport, filtration and generic vessel/cellular schematics are selected from the local animation registry. Generic mechanism visuals are labeled illustrative and never represent confirmed patient damage. Coronary scenes may add the verified OpenStax CC BY 3.0 illustration with animated framing and attribution. Lab scenes use only the supplied report display strings, including units and reference ranges. Text-only scenes use neutral, animated report cards so unrelated organs from a previous patient cannot appear. The scene metadata and clinical wording are never filled from an earlier case.

The local asset cache is intentionally curated. The service does not fetch unreviewed images during a patient job. The searchable registry, groups, per-asset license manifest and generated coverage/missing reports include 1,258 unique BodyParts3D OBJ models, curated system groups, selected user-provided Z-Anatomy/Z-Biomechanics exports and original reusable animations. Only BodyParts3D CC BY 4.0 and cleared Z-Anatomy CC BY-SA 4.0 content is selectable from the external anatomy sources. Z-Biomechanics actions are indexed for later rig review, not treated as patient symptoms. Non-commercial Z-Anatomy material and content with unresolved provenance are excluded. Procedural visuals and the Arabic local voice have separate distribution caveats in [ASSET_LICENSES.md](ASSET_LICENSES.md). The cached 3D loops originate at 640 × 360 and are composited at 1280 × 720. The animations are educational illustrations, not an anatomical reconstruction of the patient.

## Tested result

The separate DEMO-042 report contained myocardial infarction, ischemic stroke, nausea for two hours, negated headache, potassium 4.3 mmol/L, troponin I 27 ng/L and follow-up. A private isolated AI session simulated the source review and eight individual decisions. Ten scenes were generated. The service rejected a tampered plan. All four condition fixtures passed canonical admission and visual routing tests. Only DEMO-042 was newly rendered in this run.

The full job took 209.12 seconds from server receipt through verified media generation. The HTTP test measured 209.85 seconds from submission through readiness. This includes validation, voice generation, subtitle creation, assembly and verification, excluding creation of the input clinical publication and one-time asset preparation. English is 93.542 s with 2,245 frames and Arabic is 126.542 s with 3,037 frames. Each has 26 subtitle cues. Assembly alone took 46.22 s and 53.05 s respectively.

Both videos passed FFprobe, full decoding, all scene midpoint seeks, subtitle extraction, scene PCM comparisons and HTTP range retrieval. The integration test compared every scene to the input and checked for original demonstration details and unrelated organ shots. The original 56 media files and all five cached animation sequences matched their recorded checksums. Eleven new tests passed. Automated checks do not establish medical validity, Arabic pronunciation quality or full visual quality. The Arabic dataset license remains unresolved. Keep the Arabic output in private review.

## Local operation

Run from MedStory-VideoEngine. The local video environment and the frozen AI environment in the parent directory must be present. Keep the original models, source archive, mesh data, fonts, Blender previews, cached frames and FFprobe in place.

    .\.venv\Scripts\python.exe -B -m uvicorn service:app --app-dir src --host 127.0.0.1 --port 8014 --no-access-log

    .\.venv\Scripts\python.exe -B -m pytest -q tests

    .\.venv\Scripts\python.exe -X utf8 src/smoke_service.py

The last command creates a fresh fictional job and checks the output. Existing job directories and the original output folder remain separate. The original video production artifacts are regression references. Read the asset license notes before any external distribution.

Render the short, fictional bilingual asset-library preview (and no full report video) with:

    .\.venv\Scripts\python.exe -X utf8 tools\render_asset_library_preview.py

Outputs are isolated in preview/asset-library-mvp and include English/Arabic MP4s, narration-only WAVs, transcripts, SRT/WebVTT subtitles, a verification report and selected-asset attribution.
