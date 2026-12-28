# Standalone contracts

Use the generated [medical specification](medical-openapi.json) and [media specification](media-openapi.json). The [fictional examples](REQUEST_RESPONSE_EXAMPLES.json) include representative response data. The [complete fictional publication](fictional_job.json) can be submitted directly to the media service for a local demonstration. Its review ID is a placeholder.

## Medical service

Responses use ok, mode, data, error and notice. Read data only when ok is true. Failed requests provide error.code and error.message. Use the exact source ID across a review. IDs consist of 1–96 ASCII letters, digits, periods, underscores or hyphens. Review tokens are private capabilities.

| Method and route | Body or query | Response data |
|---|---|---|
| GET /health | None | Checkpoint, device, OCR readiness |
| GET /v1/conditions | None | Supported educational condition catalog |
| POST /v1/documents | Multipart file, source_id, language=en/ar/mixed, mode=experimental, fact_review=true, optional force_ocr | Pages, extraction method, evidence, warnings, timeline, review_id |
| POST /v1/symptoms | JSON source_id, text, mode=experimental | Patient-written mentions and clinical relations |
| POST /v1/symptoms/pain-locations | Same JSON | Pending region IDs and source offsets |
| POST /v1/symptom-reviews | Same JSON, at most 5,000 characters | Independent review of a single transcription, SHA-256 of exact UTF-8 text |
| POST /v1/timeline | JSON sources with source_id, source_kind, text, optional page and event_date | Ordered events and date basis |
| GET /v1/fact-reviews/{id} | None | Source pages, candidates, revision, history, source_history |
| POST /v1/fact-reviews/{id}/source-review | revision, source_checked=true, complete=true, pages containing page and text | New revision, reprocessed candidates after edits |
| POST /v1/fact-reviews/{id}/decisions | revision, fact_id, action, source_checked=true, lab fields if applicable | Updated review and audit history |
| GET /v1/fact-reviews/{id}/pain-locations | None | painLocations, verifiedPainLocations, evidence, revision, source_reviewed |
| GET /v1/fact-reviews/{id}/platform | Required revision query | Platform facts, evidence, pain, bilingual summary or null |
| GET /v1/verified-facts/{id} | None | Accepted snapshot |
| POST /v1/fact-reviews/{id}/understanding | revision | Bilingual summary, statements, citations, limitations |
| POST /v1/fact-reviews/{id}/publication | revision, strategy=template | Deterministic verified plan |

PDF, PNG and JPEG inputs are limited to 10 MiB, 20 PDF pages and 100,000 extracted characters. Offsets count Unicode code points from zero with an exclusive end. Page numbers start at one. Review the original image before accepting OCR, especially numbers, units and decimal placement. Do not normalize stored page text. A transcript edit resets decisions. Store the original source separately.

Actions are verified, rejected and corrected. A laboratory acceptance must check name, value, unit, qualifier, reference_interval, reference_unit and flag, including missing fields. Supply decimal_checked when required. Corrections must include a complete structured measurement. Rejections do not carry checked fields. A linked site must follow its parent symptom. Send one mutation at a time and use the returned revision. The gateway rejects stale revisions with 409. Blocked facts require rejection or corrected source text. Only complete source review and resolved facts permit publication. Reviews expire after 30 minutes of inactivity, and the host holds at most 32 sessions.

The platform projection retains the original candidate details under evidence. For a map update, send only the verified list after confirming revision and source identity. A pending result may contain explicit sites awaiting review. Empty arrays are valid. The [mapping](BODY_MAP_MAPPING.json) lists all platform IDs, aliases and anchor coordinates.

## Media service

Use JSON with Content-Length and at most 2 MB. Send video_plan and verified_facts from the same revision. Include source.source_id, sha256, pages, source_review, decisions and an explicit boolean fictional. For live submissions use false. The service checks the active medical session on port 8012 and replays the deterministic story. The fictional test path requires fictional=true, simulated_review=true and clinical_validation=false. Never reuse a fictional audit on real data.

Send languages explicitly as ["en"], ["ar"] or ["en","ar"]. Default omission requests both. Include the server-only bearer header when configured. The media service returns plain JSON and binary responses.

| Method and route | Result |
|---|---|
| POST /v1/jobs | 202 with job_id, state, phase, elapsed_seconds, manifest_url and error |
| GET /v1/jobs/{id} | queued, running, ready or failed |
| GET /v1/jobs/{id}/progress | Status plus per-language submitted and total frames, empty before rendering |
| GET /v1/jobs/{id}/manifest | Verified media, scenes, sources, hashes, visual assets and attribution |
| GET /v1/jobs/{id}/media/{path} | Exact manifest path, including MP4, WAV, SRT, VTT and transcript. Supports Range |
| GET /v1/jobs/{id}/described-audio/{lang} | Locally generated WAV with visual descriptions before the original scene audio |

The queue admits four jobs including the active worker. Poll every two or three seconds. Submitted frames measure progress through composition only. Wait for ready before playback. A 401 means authorization failed, 404 means an unavailable resource, 409 indicates a stale revision or unfinished media, 413 indicates an oversized submission, 422 indicates invalid data, 429 means capacity is exhausted and 503 indicates a service dependency is unavailable. Retry a failed generation only after checking its error and the current source revision.
