# MedStory AI · Hackathon MVP integration

Use [the primary plan](fixtures/primary/video_plan.json) for the first rendering pass. It is the complete deterministic publication payload, including 14 bilingual scenes, 24 accepted facts by reference and 11 educational evidence cards. Its estimated duration is 149 seconds. The source is fictional and the review was simulated in an isolated FastAPI app. No clinical validation took place.

The frozen MVP uses the experimental DistilBERT checkpoint in runs/weak-02/best, epoch 4, and the current local Qwen service. Deterministic storytelling is the default. The package contains the contract and fictional fixtures. The engine, checkpoints, real-source datasets and evaluation archives stay on the host. The [engine lock](engine-lock.json) fingerprints the local project, including its tests. The last reliability suite passed 274 tests. No model training was performed for this handoff.

## Files and first integration check

| File | Purpose |
|---|---|
| [openapi.json](openapi.json) | Live FastAPI specification, including request and response envelopes |
| [Scene](schemas/Scene.json) · [VideoPlan](schemas/VideoPlan.json) · [VerifiedFacts](schemas/VerifiedFacts.json) | Standalone JSON Schema 2020-12 contracts with local definitions |
| [anatomy.json](anatomy.json) | Supported condition and lab evidence targets |
| [Upload](examples/upload.json) · [Workflow](examples/workflow.json) | Actual multipart fields, JSON requests and responses, including failure cases |
| [Health](examples/health.json) · [Conditions](examples/conditions.json) | Captured live responses |
| [Reliability report](RELIABILITY_REPORT.md) | Post-fix regression findings and separate fresh fictional results |

Each fixture folder includes report.pdf, source.json, verified_facts.json, understanding.json and video_plan.json. The source file contains exact page text, the PDF hash, every simulated decision and the complete source-review request. IDs in examples are redacted placeholders. Never replay simulated decisions on a real report.

| Fictional scenario | Accepted facts | Scenes | Estimated duration |
|---|---:|---:|---:|
| [Type 2 diabetes and chronic kidney disease](fixtures/primary/video_plan.json) | 24 | 14 | 149 s |
| [Myocardial infarction with historical ischemic stroke](fixtures/myocardial_infarction/video_plan.json) | 9 | 6 | 67 s |
| [Ischemic stroke with an uncertain kidney condition withheld](fixtures/ischemic_stroke/video_plan.json) | 7 | 6 | 53 s |

Use the raw plan as the renderer input. For a live response, extract the data object from the API envelope. Keep the matching verified facts and source page text alongside it for review. Load the primary scene sequence first, then check both languages, source links and anatomy using the other two plans.

## Live API and source review

The host listens on http://127.0.0.1:8012. See /docs for Swagger and /openapi.json for the live contract. The local Qwen runtime stays on 127.0.0.1:8013. The frontend calls FastAPI only. A healthy experimental host reports status up, model_status experimental, model_ready false and ocr_ready true. model_ready is reserved for the production model state. Select experimental explicitly for the current checkpoint.

The response envelope contains ok, mode, data, error and notice. Check HTTP status and ok before consuming data. Display notice and page warnings prominently. Errors carry a code and message. Retain the latest server revision and serialize review mutations. Review IDs are temporary capabilities. Keep them out of logs, URLs shared with others and persistent browser storage. Reviews expire after 30 minutes of inactivity and disappear on restart.

1. GET /health and GET /v1/conditions. Check the host and supported terminology.
2. POST /v1/documents as multipart/form-data with file, source_id, language (en, ar or mixed), mode experimental and fact_review true. Use a unique source ID with letters, digits, periods, underscores or hyphens. The service accepts PDF, PNG and JPEG, up to 10 MiB, 20 PDF pages and 100,000 extracted characters. Use the returned data.review_id.
3. GET /v1/fact-reviews/{review_id}. Show the original image or PDF beside the page text. Check quality.warnings, native_text, recovered_text and OCR readings. A lab-only candidate still needs a page comparison. A recovery is a draft. Preserve the exact original and any correction.
4. POST /v1/fact-reviews/{review_id}/source-review with all page texts in order, revision, source_checked true and complete true after the reviewer checks the source. Use the corrected transcription if needed. Editing rebuilds candidates and clears prior decisions. Refresh the review and IDs. Unchanged confirmation preserves existing decisions. The packaged example checks the source after fact decisions to demonstrate the publication block.
5. POST /v1/fact-reviews/{review_id}/decisions once per candidate. Review symptom parents before linked attributes. Actions are verified, corrected and rejected. Require a deliberate source check per fact. A blocked or uncertain candidate cannot be accepted. Resolve every candidate before publication. A lab approval requires checked_fields containing name, value, qualifier, unit, reference_interval, reference_unit and flag, including fields that are absent. For a possible missing decimal explicitly confirm decimal_checked or submit a correction. A corrected lab needs the correction object with value, unit and reference_interval, including null for an absent interval. Preserve the original reading and correction history.
6. GET /v1/verified-facts/{review_id}. Only accepted facts and eligible linked attributes appear. Use this snapshot for source highlighting. Do not infer a diagnosis from symptoms or laboratory values.
7. POST /v1/fact-reviews/{review_id}/understanding and POST /v1/fact-reviews/{review_id}/story with the current revision. The latter returns the deterministic draft. Show the review state and keep publication separate.
8. POST /v1/fact-reviews/{review_id}/publication with the current revision. Only a successful reviewed_video_plan response may feed the final export. Require the same revision for the accepted facts, source and plan. A 422 means the request or review is incomplete. A 409 means the revision changed. Refresh before any further action. A missing review requires a new upload. A 503 indicates an unavailable service or capacity issue. An exported plan still carries review_status requires_review and needs editorial review before distribution.

The actual primary session advanced from revision 0 to 29 through 24 acceptances, four rejections and one source confirmation. Publication at revision 24 returned HTTP 422. A stale story request returned HTTP 409. The successful draft and publication data matched exactly. The workflow file contains selected requests and full responses. All 28 decisions are in the primary source file.

### Request examples

From the unpacked directory in PowerShell, submit the fictional PDF with curl.exe. Replace the placeholder review ID with the returned ID. The following requests illustrate individual steps. A reviewer must inspect each candidate and use the current revision.

    curl.exe -F "file=@fixtures/primary/report.pdf" -F "source_id=DEMO-EN-021-SIMULATION" -F "mode=experimental" -F "language=en" -F "fact_review=true" http://127.0.0.1:8012/v1/documents

    GET /v1/fact-reviews/{review_id}
    POST /v1/fact-reviews/{review_id}/decisions
    {"revision":0,"fact_id":"f1","action":"verified","source_checked":true}

    POST /v1/fact-reviews/{review_id}/story
    {"revision":29,"strategy":"template"}

    POST /v1/fact-reviews/{review_id}/publication
    {"revision":29}

Only the publication route is the final handoff. The optional POST /v1/fact-reviews/{review_id}/experimental-explanations takes revision and mode constrained. Its nested data.video_plan is a preview. Check data.checks and fallback_reason. It falls back to the deterministic story on validation failure. The older video-plan route is a separate draft planner. The top-level /v1/video-script, /v1/explain and /v1/transcription routes are separate utilities. They do not grant publication clearance.

## Rendering contract

Read scenes in array order and key each scene by scene_id within the plan revision. Use title.en or title.ar, narration_en or narration_ar, and on_screen_text.en or on_screen_text.ar. Keep printed lab units, ranges, decimal separators and qualifiers as supplied. Spoken wording may expand abbreviations. Never compute missing reference intervals or add labels such as normal, stage or damage. The comparison field is optional or nullable and can be unavailable.

Each patient_fact_ids entry has a corresponding source_references entry at the same index. Resolve it against verified_facts.json. Preserve all references, including nested anatomy and repeated recap facts. The source uses page numbers starting at one and zero-based Unicode code-point offsets with an exclusive end. In JavaScript use Array.from(pageText).slice(start, end).join('') on the unmodified page string. Avoid normalizing whitespace or Arabic before slicing. A corrected transcription points to its reviewed text, while the document hash still identifies the original. General education scenes can have no patient facts. Resolve medical_evidence_ids against plan.evidence, retaining the publisher, URL and excerpt. Never use an educational card as a patient-specific finding.

The anatomical targets are semantic tokens. The 3D team must bind them to its own reviewed assets. There are no mesh IDs or coordinates in this contract.

| Condition | Targets |
|---|---|
| Type 2 diabetes | pancreas, bloodstream, cells |
| Chronic kidney disease | kidneys, nephrons |
| Myocardial infarction | heart, coronary_arteries, myocardium |
| Ischemic stroke | brain, cerebral_arteries |

Use the exact target list for each scene. An empty list means no target. A symptom location in the narration does not authorize a new 3D highlight. For missing assets, render a text card and log the unbound target. Do not substitute a different organ.

| Instruction | Suggested renderer behavior |
|---|---|
| static_card | Fixed view with readable text |
| focus_semantic_targets | Frame the listed assets with a restrained camera move |
| show_text | Display the supplied card without implying a physical finding |
| highlight_targets | Highlight only the supplied targets, without inferring injury |
| illustrate_normal_function | Show general normal physiology with the evidence card |
| illustrate_general_mechanism | Use a clearly labeled general educational illustration, separate from the patient’s documented findings |

These are renderer instructions and proposed integration behavior. The API does not supply camera transforms, keyframes, meshes or an animation runtime.

## Audio, subtitles and video

1. Pick one language per audio track. Use the matching narration field verbatim. Send one scene at a time to the multimedia team's speech system. Verify Arabic pronunciation, abbreviations, decimal values and units against the source. Cache by plan revision, scene ID, language and voice.
2. Measure actual audio duration. Treat duration_seconds as a planning estimate. Accumulate measured durations and pauses into the render timeline. Extend a scene for longer speech. Preserve every fact.
3. Generate WebVTT or SRT from the approved narration and actual speech timings. Use UTF-8, Arabic shaping, bidirectional layout and readable line breaks. Keep values and units together. Provide separate Arabic and English tracks and a transcript. Check synchronization and legibility on the target display.
4. Compose audio, subtitles, text and animation against the same timeline. Retain a sidecar mapping each scene to its source and evidence IDs. Check all scene boundaries and media durations before rendering an MP4. Review both language versions and the exported video against the original report.

**Current status** — bilingual text, language switching, RTL presentation, scene navigation, visible keyboard focus styles, labeled controls, status regions and review alerts exist in the demo. The text comparison was exercised in Edge. Screen-reader workflows, full keyboard coverage, contrast compliance and WCAG conformance have not been independently tested. Audio synthesis, synchronized subtitles, realistic 3D playback and MP4 production are downstream work. No media implementation or playback is claimed here.

## Connecting from another computer

The service is loopback-only by design. For a trusted development machine, use an existing authenticated SSH connection to the AI host. Run this command on the frontend computer with the actual SSH account and host name.

    ssh -N -L 127.0.0.1:18012:127.0.0.1:8012 user@AI_HOST

Keep the tunnel open. Verify http://127.0.0.1:18012/health and open http://127.0.0.1:18012/docs. Configure the frontend development server to proxy /v1 and /health to http://127.0.0.1:18012, preserving paths, methods, multipart bodies and status codes. Use same-origin browser requests. The API has no cross-origin middleware. A server-side proxy can also connect directly on the AI host. Do not expose the model port or bind the unauthenticated demo publicly. SSH availability and cross-machine access were not tested. If no SSH service is available, use the packaged fixtures offline until the host administrator provides an authenticated private connection.

## Known limitations

The hybrid extractor can miss Arabic symptoms and ambiguous assertions. The original standalone checkpoint returned no Arabic entities on the earlier evaluation. Native Arabic recovery restored the clinical narrative in three known regression cases and two fresh cases. OCR still read ٤٫٦ as ٤٦ and Troponin I as Troponin |. The simulated review withheld both. Two active conditions remained unknown in FINAL-11. A fresh Arabic report lost a negated vomiting mention despite exact OCR. No automatic decimal placement is permitted. Review every page even when the story appears coherent.

The 12 known cases are regression evidence. The four fresh reports are fictional engineering examples. The [reliability report](RELIABILITY_REPORT.md) gives the denominators and limitations. The package is for educational prototyping with fictional data.

## Verify the bundle

Run python verify.py from the extracted directory with Python 3.10 or newer. It checks the SHA-256 manifest, reads every JSON file, verifies PDF hashes and confirms source references and fact coverage. With jsonschema installed it also validates the standalone contracts. The engine lock is a host-side fingerprint, not a requirement for rendering the fixtures. On the original project host, run ./.venv/Scripts/python.exe -m scripts.integration.freeze_mvp verify from the project root to check the engine files against the lock.
