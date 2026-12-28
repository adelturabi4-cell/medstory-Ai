# Verified Facts Gateway

The local service runs on http://127.0.0.1:8012/. Use the [interactive contract](http://127.0.0.1:8012/docs) or the [OpenAPI snapshot](openapi.json). The gateway is a local review workflow for fictional reports. Verification means that a reviewer attested to this specific source and fact. It does not mean clinical validity. There is no identity provider or independent verification of the reviewer.

## Review lifecycle

1. Upload the original using POST /v1/documents with multipart fact_review=true and an extraction mode. The optional flag is off by default. The gateway stores the server's own extraction and returns data.review_id. Use the opaque review ID only within the current local session. It is a bearer capability.
2. GET /v1/fact-reviews/{review_id} returns the immutable original report, candidates, revision and the decision history. The report holds original page text, OCR readings, word boxes, confidence and source coordinates. Evidence offsets are zero-based, end-exclusive Unicode code points in the original page text. Original text means the initial PDF extraction or OCR transcription, which may contain errors. Check the page image itself before making a decision.
3. POST /v1/fact-reviews/{review_id}/decisions accepts a single decision for one candidate. The revision must match the most recent review. Each successful decision increments it once. A stale write returns 409. Unknown reviews return 404 and invalid decisions return 422. Rejected decisions are final within the review. The history records the before and after values, timestamp, fields checked and decision.
4. GET /v1/verified-facts/{review_id} returns only accepted patient facts in schema version 1.0. The output is empty until explicit decisions. The evidence pointer includes source_id, page, offsets, document hash and extraction method. Retrieve the original quote from the review endpoint for audit. A corrected value may differ from the quote. Use the approved measurement for downstream processing.
5. POST /v1/fact-reviews/{review_id}/video-script with the exact revision and language creates a source-linked template preview. It uses accepted current facts only. There is no free-text input, LLM call or diagnosis. The legacy /v1/video-script route is scoped to general education. Do not use that route for the verified handoff.

Each session lives in one process, with a 30-minute idle timeout and a maximum of 32 active sessions. A server restart discards sessions. Export the review JSON to retain the audit. The export contains original evidence and is separate from the verified-facts response. Do not distribute review IDs or original records.

## Decisions

- extracted is a pending candidate. requires_review is a pending candidate with an issue or an eligibility restriction. Neither is released.
- verified accepts the displayed evidence after source comparison. corrected accepts a replacement laboratory measurement after checking the source. rejected withholds the fact and retains its audit trail.
- Each action requires source_checked=true as a strict JSON boolean. A single action cannot accept another item. No page-level approval is supported. Reviewing a symptom does not approve its duration, location, grade, spread or other associations.
- Unknown, uncertain, family-history and ambiguous condition mentions cannot become accepted patient facts. Historical and negated events can be retained with their explicit assertion. Only documented events can enter current narration. A relation requires a supported link and an accepted parent symptom. Rejecting the parent removes its attributes from the released facts.
- Every lab, including a native PDF lab, requires explicit checks of name, value, unit, reference_interval, reference_unit, qualifier and flag. Check missing fields against the page. OCR disagreement, low confidence or missing confidence does not automatically approve anything. A numeric value and a recognized unit are required. The gateway checks number syntax, interval ordering, compatible reference units and conflicting flags. A missing interval stays null when verified as absent. It never supplies a default interval.
- A correction replaces the measurement fields and preserves the original test name and source anchor. Include every printed field, including explicit qualifiers and flags where applicable. Null represents absence. Values are strings so the original digits and decimal separators survive. Correcting a lab never changes the original OCR output. A source-level edit in the demo is a separate draft and disables the current handoff. Reanalyze the original file to start a new review.

## Request examples

Upload a fictional source from PowerShell. Use the returned ID for the review and use the candidate ID and current revision from that review.

    curl.exe -F "file=@data/extraction_verification/verify-12.pdf" -F "source_id=verify-12" -F "mode=experimental" -F "language=ar" -F "fact_review=true" http://127.0.0.1:8012/v1/documents

A human reviewer who has checked the original can submit a corrected lab. This example refers to the fictional potassium case only. It is not an automatic correction rule.

    {
      "revision": 0,
      "fact_id": "f7",
      "action": "corrected",
      "source_checked": true,
      "checked_fields": ["name","value","unit","reference_interval","reference_unit","qualifier","flag"],
      "correction": {"value":"٤٫٤","unit":"mmol/L","reference_interval":null,
                     "reference_unit":null,"qualifier":null,"flag":null}
    }

For an entity, submit only the decision fields. The following example is for a separately reviewed fact. It does not inherit approval from another item.

    {"revision":1,"fact_id":"f2","action":"verified","source_checked":true}

To reject a fact, specify action rejected without any checked_fields or correction. For a template preview, send the latest revision and language.

    {"revision":1,"language":"ar"}

[Example verified facts](audit/verified_facts/verified-facts.json) · [Audit with original OCR and correction](audit/verified_facts/review-history.json) · [Preview](audit/verified_facts/verified-script.json)

## Known-case checks

The [regression output](audit/verified_facts/known-failures.json) is separate from the archived evaluation. These are three known failures checked again on the original fictional PDFs. No fresh performance estimate was calculated.

- Case 07. The neural candidate Denies had confidence 0.64541. The decoder now rejects a standalone denial verb as negation_cue_only. The live result retained chest pain as documented and nausea as negated. A separate test retained the unfamiliar symptom formication.
- Case 04. The Arabic condition was marked unknown because the historical qualifier followed the condition. The assertion detector now recognizes the immediate postnominal cue and the explicit preceding historical heading. The live result was historical. Negation, uncertainty and family history take precedence.
- Case 12. OCR still returned ٤٤. The gateway returned no accepted facts initially. An incomplete lab decision returned 422. A simulated reviewer decision on the fictional source released exactly one corrected row with ٤٫٤ mmol/L and null reference interval. The audit preserved the initial OCR text and readings. The template narrated only that corrected row. These captured API examples are software tests with redacted session IDs, without clinical or human sign-off.

The live Brave demo loaded the same fictional source, showed the original image, displayed all seven candidates and started with zero accepted facts. The corrected value was entered in the individual lab form. The human attestation step was blocked by automatic approval review. The UI remained at zero accepted facts with the script button disabled. The human approval step is pending.

Run the known-case software checks and the full tests from the project root. The known-case script writes only the new audit directory. It does not recompute the sealed evaluation.

    .\.venv\Scripts\python.exe -m medstory.experimental
    .\.venv\Scripts\python.exe -X utf8 -m scripts.verification.gateway_check
    .\.venv\Scripts\python.exe -m pytest -q --tb=short
