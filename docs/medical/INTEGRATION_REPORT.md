# MedStory AI end-to-end integration report

## Decision

The local experimental demo is functional. The English checkpoint requires review for every extraction. Arabic entity extraction and scanned Arabic laboratory results are unsuitable for reliable use. No additional training or checkpoint changes occurred. The best weights retained SHA-256 cef634342240ad935540ba946101c1e8f001428cd90cffa9a9bd3bb55b453381.

[Frontend handoff](EXPERIMENTAL_API.md) · [20 fictional reports](../data/integration/reports/) · [Reference annotations](../data/integration/reference.json) · [Per-case results](../data/integration/integration.json) · [Full HTTP captures](../data/integration/results/) · [Source comparison](../data/integration/gap.json)

## Scope and review status

The experiment uses runs/weak-02/best, epoch four, on CUDA. The server reported experimental with model_ready=false and OCR available. All 20 reports are fictional and visibly marked for testing. Ten use English and ten Arabic. Six use native PDF text and 14 are image-only PDFs. There are 24 pages and 52 clinical lines. Each condition appears in four reports. Four additional reports contain only laboratory observations. The set includes negation, uncertainty, family history, explicit severity and spread.

The reference was authored from the written scenarios before model inference, independently of the model output. A second check verified exact source slices, condition identifiers, expected wording and file hashes. The expected annotations were frozen with a SHA-256 digest before scoring. No second human or clinician independently adjudicated these annotations. This limits the results to engineering tests. The reference contains 66 entities and 18 observations, including three imaging or ECG references. Each reference span uses original scenario offsets. The comparisons use exact label and quote with multiplicity per report, plus a separate check that every returned offset slices the actual extracted text. This avoids treating page headers and OCR whitespace as offset errors. It can miss an occurrence error when identical phrases repeat.

## Results

| Path | Language | Exact | Predicted | Expected | Micro F1 |
|---|---|---:|---:|---:|---:|
| PDF to neural entities | English | 28 | 38 | 32 | 0.800 |
| PDF to neural entities | Arabic | 0 | 0 | 34 | 0.000 |
| Direct original text | English | 28 | 36 | 32 | 0.824 |
| Direct original text | Arabic | 1 | 1 | 34 | 0.057 |
| PDF to literal conditions | Both | 14 | 14 | 16 | 0.933 |
| PDF to observations | English | 12 | 13 | 14 | 0.889 |
| PDF to observations | Arabic | 0 | 3 | 4 | 0.000 |

The model returned 28 exact matches out of 66 expected across the PDFs. There were 38 misses and ten extra labels. The document-level misses were eight conditions, 11 symptoms, six body regions, six locations, four durations, two pain grades and one spread. The extra labels were six symptoms, two body regions and two locations. The English misses were fatigue, frequent urination, for a month and thirst. Incorrect fragments included RT from the fictional header, Che, Mil and fat. The model also labeled heart and attack inside a denied heart attack. Brain in an imaging phrase was labeled as a symptom location. These are unsupported interpretations of real substrings. A source quote alone cannot establish its label.

The Arabic direct-text model found one symptom and no other entities. The literal matcher recognized all 16 condition phrases on original text and 14 on PDFs, missing two Arabic phrases after OCR. Four expected symptom context checks failed because the corresponding neural span was absent or incomplete. The literal condition matcher retained the expected context flags on the original text. All four lab-only reports returned zero condition IDs and zero neural entities. No unsupported disease IDs were observed in the tested outputs.

OCR changed or omitted 13 of 52 clinical lines. The Arabic script header and some clinical lines were dropped. The English troponin I assay was read as a vertical bar, and the superscript in an eGFR unit became a question mark. In report 19 the fictional Arabic HbA1c value ٦٪ became 1. The parser preserved that incorrect OCR transcription. Missing or altered values require comparison to the page image. A high OCR confidence cannot guarantee correct units or numbers.

All 20 timeline requests matched the document events. Ten explicit dates were preserved as unconfirmed, and undated Arabic reports retained null dates. The catalog matched all four educational mappings. The 20 explanation and script requests used checked scenario text after transcription review, with 24 scenes. Each scene matched the source quote, source ID and page. Definitions were confined to explicitly mentioned conditions. No unsupported patient-specific diagnosis, treatment or causal claim was observed in these scripts. The review gate blocks unchecked excerpts. Template output still requires human review. The UI was verified in Brave with two rendered PDF pages and a two-scene script. The first embedded PDF preview was blocked, so the UI now uses local PNG rendering.

## PMC and CADEC agreement

The existing held-out results contain 556 PMC summaries and 85 CADEC posts. They measure agreement with incomplete labels. The original constrained micro F1 was 0.849 for PMC and 0.204 for CADEC. Restricting scoring to symptom_type and condition gives 0.962 for PMC (3,232 matches of 3,465 predictions and 3,253 references) and 0.385 for CADEC (106 matches of 426 predictions and 124 references).

CADEC has no reference coverage for five heads. Those heads produced 487 predictions, which were counted as unmatched in the original comparison. Of 318 unmatched CADEC symptom predictions, 179 overlapped only ADR labels, 37 overlapped only Symptom labels, 87 had no original annotation overlap, and the rest intersected other or multiple categories. Overlap does not establish semantic correctness. Differences in annotation scope, sentence style and span granularity remain important. PMC labels were generated with rules, so agreement can reflect learned annotation patterns. The English-only training set cannot support an Arabic accuracy claim.

## Implemented and pending

Implemented locally are read-only experimental loading, explicit readiness gating, upload, OCR, source-linked lab and entity extraction, timeline ordering, educational anatomy metadata, template explanations, script generation, editable transcription, a review gate and JSON inspection. The app serves the fictional samples and renders bounded previews. Existing production readiness remains separate.

Pending work includes independent bilingual adjudication, Arabic OCR and model improvements, reliable numeric and unit verification, better distinction between symptom sites and test names, and calibration on reviewed data. The anatomy output is metadata for a frontend, with no 3D rendering. Script generation produces text, with no rendered video or audio. Live Ollama generation was outside this test. No patient-facing deployment is approved.

## Reproduction

Use the existing files and start the server in one PowerShell window. Run the checks in another.

    .\.venv\Scripts\python.exe -m medstory.experimental
    .\.venv\Scripts\python.exe -m scripts.integration.run
    .\.venv\Scripts\python.exe -m scripts.integration.gap
    .\.venv\Scripts\python.exe -m pytest -q --tb=short

The full suite passed 99 tests in 54.75 seconds. The fixture generator and reference builder are in scripts/integration. Preserve the frozen reference and reports when rerunning the evaluation. Regenerating PDFs may change their binary hashes. Re-freeze any regenerated set before a new experiment. The integration runner checks the original digest and writes per-case responses and a summary under data/integration.
