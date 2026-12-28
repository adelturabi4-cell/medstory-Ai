# Frontend integration

Run the service on `http://127.0.0.1:8000` as described in the [README](../README.md). The [OpenAPI contract](openapi.json) includes all request and response fields. The live schema is at `/openapi.json`. Use a same-origin frontend proxy for browser clients. The service has no user authentication, records database or upload archive.

All success responses have `ok=true`, `mode`, a typed `data` object, `error=null` and `notice`. Failures return `ok=false`, `mode="error"`, `data=null` and `error.code` and `error.message`. Invalid inputs return 422, oversized files 413, unavailable components 503. No patient text is included in validation errors. Use non-identifying source IDs. Treat all returned text as plain untrusted content.

| Route | Request and response |
|---|---|
| GET `/health` | Process status, model status, model_ready, device, epoch, OCR availability, Ollama configuration and baseline availability |
| GET `/v1/conditions` | Bilingual catalog keyed by condition ID. Includes general display anatomy, aliases, definitions and references |
| POST `/v1/symptoms` | Patient text and source ID. Returns source text, mentions and independent literal condition matches |
| POST `/v1/documents` | Multipart PDF, PNG or JPEG. Returns extracted pages, OCR metadata, mentions, copied observations and dated source excerpts |
| POST `/v1/timeline` | Patient and document excerpts. Returns dated lines followed by unknown or ambiguous dates |
| POST `/v1/explain` | Confirmed excerpts. Returns original evidence, glossary-assisted simplifications, sourced definitions and questions |
| POST `/v1/video-script` | Same request as explain. Adds ordered scenes, visual cues, captions, narration and estimated seconds |

## Extraction and readiness

The trained mode is available only for an explicitly non-synthetic checkpoint. `model_ready` indicates loading success, never clinical validation. `model_status` is `missing`, `load_error`, `trained` or `synthetic_demo`. Configure `MEDSTORY_RUN` before starting Uvicorn. The default is `runs/production`. `MEDSTORY_DEVICE` accepts `auto`, `cuda` or `cpu`. Restart after training.

Synthetic example request to `/v1/symptoms`

```json
{"source_id":"note-1","text":"ألم في الصدر ٤/١٠ منذ يومين","mode":"baseline_rules"}
```

The `baseline_rules` mode makes only rule matches and returns null confidence. The default `trained` returns 503 until the trained extractor is available. To inspect the smoke pipeline separately, set `$env:MEDSTORY_RUN='runs/smoke'` and request `synthetic_demo` explicitly. Clear it with `Remove-Item Env:MEDSTORY_RUN` before starting a normal service.

Each `mentions[]` object includes a label, exact text, zero-based start and exclusive end, context, flags, `status="unverified_mention"` and confidence. Neural confidence is the minimum selected token probability in the span. It is uncalibrated and conveys no probability of disease. Flags such as `negation_in_context`, `uncertainty_in_context`, `family_in_context`, `history_in_context` and `ambiguous_abbreviation` are heuristic context warnings. Their absence proves nothing about assertion status. Keep a visible link to the parent source and display the quote in context.

Every neural mention carries `review_required` in its flags. Show it as a candidate for review alongside its original text. `outside_baseline_vocabulary` indicates that the baseline expression did not match the entire span. It can signal a valid new expression or an incorrect label or fragment. Keep the candidate out of confirmed findings until reviewed. Raw BIO candidates and rejection reasons are available in the offline decoder audit only.

The additional `condition_mentions[]` array is always literal dictionary evidence, independent of the model. It may overlap a `condition` span in `mentions[]`. Deduplicate by source, page, offsets and ID. Do not count duplicates as corroboration. Treat `educational_anatomy` as a general illustration and never as a reported injury site. For a symptom map, show separately confirmed explicit `location` or `body_region` spans. A patient's text remains patient-reported even when it uses diagnostic vocabulary.

## Documents

Send multipart fields `file`, `source_id`, optional `language` (`mixed`, `ar` or `en`), optional `force_ocr` and `mode`. Default `text_only` returns `mentions=null` and separately labeled literal dictionary and test-name matches. Optional extraction modes match the symptom endpoint. Use a reviewed synthetic file for development.

```powershell
curl.exe -F "file=@sample.pdf" -F "source_id=doc-1" -F "mode=baseline_rules" http://127.0.0.1:8000/v1/documents
```

Each page includes `page` (1-based), `text`, `method` (`pdf_text` or `ocr`), `ocr_confidence` (Tesseract mean, 0–100 or null), `needs_review`, `mentions`, `condition_mentions` and `observations`. The original source ID and kind are on the parent. `observations` copies recognized test names and literal values where available, including brain imaging, ECG, troponin, eGFR, creatinine, glucose and HbA1c. No thresholds, grading, staging or causality are derived. Check missing units and OCR digits in the original. A document can contain named conditions with no symptoms, or measurements with no condition.

Native PDF text uses the PDF's stored order. OCR runs on images and pages without text. Set `force_ocr=true` for broken text layers or mixed text and scanned content. Review Arabic reading order and tables manually. Limits are 10 MiB, 20 pages, 30,000 characters per page, 100,000 per document and 16 megapixels per image. Upload parsing may temporarily spool to disk. The application does not retain the original.

## Timeline

```json
{
  "sources": [
    {"source_id":"doc-1","source_kind":"document","page":2,"text":"2026-01-12 Possible CKD. eGFR 48 mL/min/1.73m²."},
    {"source_id":"note-1","source_kind":"patient","event_date":"2026-01-10","text":"Fatigue."}
  ]
}
```

Submit distinct source/page pairs, up to 60 sources and 100,000 total characters. Each nonblank line becomes an evidence event. `event_date` is an optional user-supplied ISO date applying to that source. Otherwise a single valid YYYY-MM-DD occurrence, including Arabic-Indic digits, produces `date_basis="text_date_unconfirmed"`. Multiple dates, invalid dates and undated lines keep null dates and stable input order at the end. No onset, progression or relation between nearby events is inferred. All offsets, including nested condition and observation offsets, refer to the parent page text in Unicode code points.

## Explanations and scripts

```json
{
  "language":"ar",
  "mode":"template",
  "sources":[
    {"source_id":"doc-1","source_kind":"document","page":2,"start":0,"event_date":"2026-01-12","text":"اشتباه في احتشاء دماغي.","confirmed":true}
  ]
}
```

Pass up to ten excerpts totaling 3,000 characters after source review. `confirmed=true` means the transcription and source have been checked. It does not turn uncertainty into fact. The caller must verify the page, quote and starting offset against its own source store. Return fields include `source.quote`, `simplified`, `glossary`, `condition_mentions`, `educational_definitions`, `question` and `review_required=true`. Definitions include links to reference material and are separate from patient evidence. Scripts use supplied event dates for ordering. Narration quotes the source verbatim with possible inline glosses, general definitions and a suggested question for review. No ungrounded cause, advice or treatment is added. Review the draft before display or video rendering.

## Optional local language model

The existing multilingual Qwen model is independent of custom training. The service never installs or fetches it. If a separately approved local Ollama installation already serves `qwen2.5:1.5b`, set `$env:MEDSTORY_OLLAMA='1'` before starting the API and send `"mode":"ollama"`. Only reviewed source text, source kinds and allowed terms go to `127.0.0.1:11434/api/chat`. Environment proxies and external hosts are excluded. Health shows only the configuration flag. Missing runtimes, timeouts or invalid plans return 503, with no silent fallback. The default template works offline without this runtime.

The local model plans an ordered explanation using allowed term keys, review questions and visual choices. Output validation rejects invented fields, absent source terms or reordered indices. The renderer supplies the final text. This deliberately limits simplification to the available glossary and definitions. See the [NCI lumbar](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/lumbar) and [bilateral](https://www.cancer.gov/publications/dictionaries/cancer-terms/def/bilateral) entries and the [reference catalog](../configs/conditions.json).
