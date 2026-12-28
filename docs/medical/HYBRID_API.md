# Experimental review API

Start the server from the repository root with .\.venv\Scripts\python.exe -m medstory.experimental. Open http://127.0.0.1:8012/ and choose Sample · Clinical follow-up. Use only fictional inputs. The reviewer keeps the original and the edit history in memory. Save review JSON before resetting. That export is a local audit record, without authentication or tamper protection.

The live [OpenAPI schema](openapi.json) describes the shared endpoints. The original experimental contract and earlier evaluation are archived separately. Use the standard ok, mode, data, error and notice envelope. The health endpoint reports experimental readiness separately from production readiness.

## Ingest

    curl.exe -F "source_id=sample" -F "language=en" -F "mode=experimental" -F "file=@data/integration/MedStory-Sample-Report.pdf" http://127.0.0.1:8012/v1/documents

Use language ar or mixed for OCR where appropriate. force_ocr=true forces rasterization. A page contains original text, layout rows of cells, sections, mentions, condition_mentions, laboratory and clinical_observations. The legacy observations field remains a list of literal test mentions. Offsets are zero-based, end-exclusive Unicode code points within the page. For JavaScript use Array.from(page.text).slice(start,end).join(""). Boxes are [left,top,right,bottom] in PDF points or OCR image pixels, with origin at the upper left. For Arabic use logical source order.

Render laboratory name, value, qualifier, unit, reference_interval, reference_unit, flag, comparison and issues. Values and bounds are strings, retaining their original digits. Null means unavailable. above, below and within are comparisons against the printed bounds only. Missing, incompatible, ambiguous or OCR measurements have comparison unavailable. Use review_required and issues to display uncertainty. Show the associated cells and source page.

Render symptom, duration, location, severity, pain_score and spread from clinical_observations. The evidence objects include source offsets and may be null. Preserve overlapping labels. Group by assertion, with documented, negated, uncertain, historical, family_history and unknown shown separately. The condition catalog provides educational anatomy. A match alone does not establish a patient diagnosis. A null confidence indicates literal extraction. Neural scores are uncalibrated. All proposals require review.

[Captured sample](audit/sample-after.json) · [Forced OCR](audit/sample-ocr.json)

## Reanalyze edited text

POST /v1/transcription with application/json. Provide numbered pages of one document. The experimental server recomputes the evidence and chronology. Coordinates are discarded and offsets now refer to the new transcription. Keep the original and previous review snapshots. Clear approval, pending corrections and scripts whenever the transcription changes.

    {"sources":[{"source_id":"sample","page":1,"source_kind":"document","text":"Confirmed CKD. Glucose 91 mg/dL."}]}

## Generate a reviewed script

POST /v1/video-script with application/json. Supply current reviewed excerpts, confirmed=true and a corrections array for each source. Up to ten sources and 3,000 characters total. The start field on each source defaults to zero. Any correction offset is absolute within the page. For a nonzero excerpt start, subtract it when checking the quote. Stale or duplicate corrections return 422. Recheck the entire transcript and confirm again after changes.

    {"language":"en","sources":[{"source_id":"sample","page":1,"source_kind":"document","text":"Confirmed CKD. Glucose 91 mg/dL.","confirmed":true,"corrections":[{"label":"condition","text":"CKD","start":10,"assertion":"historical","excluded":false}]}]}

The server preserves the quote and echoes corrections. A historical or excluded condition suppresses its definition. A documented override cannot promote a negated or uncertain mention. The server records conflicting_assertion. For newly reviewed requests, definitions are limited to explicit documented conditions. Legacy requests without corrections may include general definitions for uncertain or unknown mentions. They must never drive a patient-specific animation. The template uses source text and general education. It does not generate clinical advice. Review warnings and the final narration before use. [Original script](audit/sample-script.json) · [Edited script](audit/sample-corrected-script.json)

The demo keeps a timestamped before/after trail. Change a label or assertion in Entities, or edit the source wording for a lab. Reanalyze edited text and review the new offsets. Export the review JSON to retain the original, corrections and generated script. The API remains stateless. The browser must reject responses from earlier revisions.
