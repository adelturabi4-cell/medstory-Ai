# MedStory AI experimental API

For the current review and laboratory fields see [Hybrid API](HYBRID_API.md). The archived examples below predate the hybrid changes.

Open [the local reviewer](http://127.0.0.1:8012/) or [interactive API reference](http://127.0.0.1:8012/docs). Start from the workspace root in PowerShell.

    .\.venv\Scripts\python.exe -m medstory.experimental

The experimental server listens only on 127.0.0.1:8012. It verifies the SHA-256 of runs/weak-02/best/tagger.safetensors, uses the checkpoint tokenizer and requires experimental metadata. Startup fails if validation fails. Use fictional inputs. The standalone UI uses same-origin requests. For a separate frontend use a local same-origin proxy. No authentication or persistent upload storage is implemented. Stop the server with Ctrl+C when running interactively.

[OpenAPI](../data/integration/experimental-openapi.json) · [Captured requests and responses for a two-page report](../data/integration/results/fictional-01.json) · [Lab-only example](../data/integration/results/fictional-09.json) · [Arabic OCR example](../data/integration/results/fictional-19.json)

## Status and modes

GET /health returns the tested state below. Device may change on another machine.

    {"ok":true,"mode":"status","data":{"status":"up","model_status":"experimental","model_ready":false,"device":"cuda","epoch":4,"ocr_ready":true,"ollama_enabled":false,"baseline_available":true},"error":null,"notice":"Educational use only. Check the original source and review uncertainty before use."}

Use model_status to select experimental mode. model_ready is reserved for production. The default trained mode on /v1/symptoms returns 503 on this instance. The ordinary application rejects experimental requests. Every neural candidate carries status unverified_mention and a review_required flag. Confidence is a minimum token score, with no calibration. The UI should expose the quote and surrounding context, including negation, uncertainty and family history flags. A missing flag carries no assurance of a positive finding.

## Report ingestion

    curl.exe -F "file=@data/integration/reports/fictional-01.pdf" -F "source_id=fictional-01" -F "language=en" -F "mode=experimental" http://127.0.0.1:8012/v1/documents

Use multipart file, source_id, language (ar, en, mixed), mode and optional force_ocr. Default mode is text_only. PDF, PNG and JPEG are supported up to 10 MiB. PDF limit is 20 pages. Use a distinct opaque source ID per report. The response contains pages and events. Fields include page, method, needs_review, ocr_confidence, text, mentions, condition_mentions and observations. Offsets are zero-based Unicode code points, end exclusive, relative to the extracted page. Convert with Array.from(page.text).slice(start,end).join("") in JavaScript. Keep OCR transcriptions available for comparison with the original. Data from edited text needs fresh offsets.

An actual condition mention from page one of the example, with the educational display mapping.

    {"start":40,"end":55,"text":"Ischemic stroke","label":"condition","context":"2025-03-07 Ischemic stroke documented.","flags":[],"confidence":null,"status":"unverified_mention","condition_id":"ischemic_stroke","educational_anatomy":{"system":"cerebrovascular","region":"brain"},"method":"literal_dictionary"}

Use GET /v1/conditions for the complete bilingual catalog. A literal match may duplicate a neural span. Deduplicate by source, page, label and offsets for display. An anatomical region describes a general teaching view. T2D uses glucose_regulation with a null region. Preserve independent symptom locations. The lab engine returns literal test mentions, sometimes without a numeric value. Verify units and values in the image before display.

## Other requests

POST /v1/symptoms accepts JSON and labels the source as patient-reported. Use /v1/documents for document provenance.

    {"source_id":"fictional-note","mode":"experimental","text":"Weakness in the left arm for two days."}

POST /v1/timeline accepts reviewed source text. For a document, the upload response already includes the same event structure.

    {"sources":[{"source_id":"fictional-01","source_kind":"document","page":1,"text":"2025-03-07 Ischemic stroke documented."}]}

Dates in text carry text_date_unconfirmed. User-provided event_date takes precedence. Unknown dates are null. Events are line excerpts with page-relative offsets. Multiple dates on one line are ambiguous.

POST /v1/explain and /v1/video-script accept the same JSON. Set confirmed only after checking the excerpt and its position in the source. The source quote remains separate from general educational definitions. Up to ten excerpts and 3,000 characters are accepted. The template produces narration, captions, source links, visual hints and estimated duration. Each script needs review.

    {"language":"en","mode":"template","sources":[{"source_id":"fictional-01","source_kind":"document","page":1,"start":0,"text":"2025-03-07 Ischemic stroke documented.","confirmed":true}]}

If an excerpt is drawn from the original extracted page, use its actual page offset. In this example the checked transcription starts at zero. In the demo, edits affect script generation only. Upload-derived entities and timeline still point to the original extraction.

Errors use the same envelope with ok=false, mode=error, data=null and an error object. Handle 422 for malformed input, 413 for size limits and 503 for unavailable components. The separate /demo/preview route accepts a PDF multipart file and returns a pages array of base64 PNG images. It is a local UI helper outside the versioned API. The demo uses rendered pages because the browser blocked the embedded PDF plugin.
