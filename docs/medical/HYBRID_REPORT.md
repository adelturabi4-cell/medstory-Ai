# MedStory hybrid extraction report

**Experimental review only. Hold bilingual training and clinical deployment.** The local service is running on http://127.0.0.1:8012/. The existing weak-02 best checkpoint passed its pinned SHA-256 check. No parameters, training configuration or earlier evaluation results were changed.

[Root causes](HYBRID_ROOT_CAUSES.md) · [Review API](HYBRID_API.md) · [Bilingual sources and training gate](BILINGUAL_DATA.md) · [All scores and disagreements](audit/hybrid-evaluation.json)

## Reproduction

From the project root, start the experimental server in a separate terminal. Run the following commands in PowerShell. The evaluation refreshes only hybrid audit outputs. The review pack is already present. The sample PDF stays outside the training pipeline.

    .\.venv\Scripts\python.exe -m medstory.experimental
    .\.venv\Scripts\python.exe -X utf8 -m scripts.integration.hybrid_eval
    .\.venv\Scripts\python.exe -m pytest -q --tb=short

127 tests passed in 30.38 seconds, including the original 99 and 28 new cases. One Starlette TestClient deprecation warning about httpx. The additional tests cover native and rasterized tables, repeat values, unit incompatibility, missing bounds, Arabic numerals, six assertion classes, scope, spread, ambiguous timing, unknown vocabulary, imaging names, stale corrections and script safety. Node syntax checking passed. The browser automation host was unavailable for the final UI check. The live API was exercised separately, including an edited-transcript round trip.

## Before and after

Ten English and ten Arabic fictional reports. The evaluator checks the source slice for every prediction, then counts exact label and case-sensitive quote matches within each report, including multiplicities. PDF page offsets cannot be equated with offsets in the concatenated reference. The JSON contains per-label precision, recall, F1 and all misses and extras. The test examples were visible during development. These are engineering agreement figures on a small, familiar set. No independent clinician reviewed the annotations.

|Input|Version|Matched / expected|Predicted|Precision|Recall|Micro F1|
|---|---|---:|---:|---:|---:|---:|
|English text|Before|28/32|36|77.8%|87.5%|82.4%|
|English text|Hybrid|31/32|32|96.9%|96.9%|96.9%|
|English PDF|Before|28/32|38|73.7%|87.5%|80.0%|
|English PDF|Hybrid|31/32|32|96.9%|96.9%|96.9%|
|Arabic text|Before|1/34|1|100%|2.9%|5.7%|
|Arabic text|Hybrid|34/34|34|100%|100%|100%|
|Arabic PDF|Before|0/34|0|Undefined|0%|0%|
|Arabic PDF|Hybrid|25/34|25|100%|73.5%|84.7%|

### Hybrid PDF results by label

|Label|English matched / expected|English F1|Arabic matched / expected|Arabic F1|
|---|---:|---:|---:|---:|
|body_region|5/5|100%|5/6|90.9%|
|symptom_type|7/8|87.5%|5/8|76.9%|
|location|5/5|100%|5/6|90.9%|
|pain_severity|2/2|100%|1/2|66.7%|
|duration|3/3|100%|2/3|80.0%|
|spread|1/1|100%|1/1|100%|
|condition|8/8|100%|6/8|85.7%|

The English disagreement is Chest pain versus the reference pain. The longer phrase keeps its intended context. The Arabic misses are two conditions, three symptoms, one duration, one grade and two anatomical labels. Five reports lost clinical lines. The Arabic lab-only images also contain garbled numerals and units. They carry no gold entity spans, so entity F1 does not measure those errors. The JSON includes both OCR readings for comparison with the original text. An Arabic-only reduction in raster scale dropped recovery to 21/34. The two-scale selection used a confidence threshold and retained a single complete reading with its own boxes. This recovered 25/34 compared with 24/34 at the original scale alone. OCR remains review-only.

All 66 original annotations aligned to the checkpoint WordPiece boundaries. Arabic had 175 tokens for 88 word groups, including 83 continuation pieces and one unknown. English had 290 tokens for 158 groups, including 74 continuations and no unknowns. The 3,008 training examples were English, with 2,628 PMC automatic and 380 CADEC source annotations. Fragmentation increases the number of decisions per mention. The language coverage gap is consistent with poor transfer, but this comparison cannot isolate its cause. The gains come from deterministic extraction, evidence checks and OCR changes with the same weights. No post-training English regression measurement applies.

The separate draft pack scored 40/40 Arabic with 42 predictions, 21/21 English with 23 predictions and 15/15 mixed with 15 predictions. Four extra spans are jaw anatomy and location nested inside spread in a pair of fictional examples. These may be missing reference annotations. The pack was authored for this work and needs independent review.

## Sample checks

[Before](audit/sample-before.json) · [Native](audit/sample-after.json) · [Forced OCR](audit/sample-ocr.json) · [Reviewed script](audit/sample-script.json) · [Edited script](audit/sample-corrected-script.json)

|Test|Value|Printed interval|Comparison|
|---|---|---|---|
|HbA1c|8.2%|4.0–5.6|Above|
|Fasting glucose|155 mg/dL|70–99|Above|
|Serum creatinine|1.8 mg/dL|0.7–1.3|Above|
|eGFR|43 mL/min/1.73 m2|Unavailable|Unavailable|
|Potassium|4.7 mmol/L|3.5–5.1|Within|

The original response contained five lab names and zero structured measurements. The native path matched 5/5 names, values, units and interval states, including the missing eGFR interval. Forced OCR matched 4/5 names, values and units and 3/5 interval states. HbA1c became HbAic and the potassium interval was unreadable. All OCR comparisons were withheld. This is one fixture, with no population-level accuracy estimate.

All six requested assertions matched. Type 2 diabetes and CKD were documented. Chest pain and shortness of breath were negated. Myocardial infarction and ischemic stroke were uncertain. All three positive symptom groups matched, including seven requested links. Fatigue had three weeks. Tingling had both feet and ten days. Burning pain had soles of both feet, Mild, 3/10 and five days. Neither TA nor RT appeared. No anatomical label was assigned to burning. No symptom-to-disease causal relation was added.

Manual inspection of the sample script found zero unsupported patient-specific claims. Its source quote matched the page, with all lab values preserved. Two general definitions were included and the unconfirmed conditions triggered no definitions. A simulated review changed glucose to 151 and diabetes to historical. The API returned the new value, omitted the old value and retained only the CKD definition. These checks cover two template scripts. The template quotes reviewed text verbatim, so a reviewer must correct errors in the underlying transcription. Assertion edits alone do not rewrite a quotation.

## Remaining limits

The parser supports a finite lab catalog, explicit numeric ranges and common units. Multi-column reading order, unrecognized names, conflicting flags, qualified values, OCR and mixed-direction tables still require review. The relation and assertion rules can miss cross-sentence context, ambiguous conjunctions, indirect statements and dialect variants. A reviewer can change labels, assertions and source wording. The demo keeps the audit trail in memory until exported. The service does not independently authenticate a reviewer or verify edited text against the image. The full browser interaction remains unverified. No independent clinical validation or bilingual training has taken place.
