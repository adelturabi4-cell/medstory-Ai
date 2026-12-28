# MedStory AI reliability checks

**Demo decision — use deterministic drafts with source review.** The recovered pages carry explicit warnings. A reviewed export requires complete page review and an individual decision for every candidate. The four fresh reports are a small fictional engineering check. They provide no independent clinical validation.

## Results

The original 12 reports were known failures during development. Their rerun measures regression performance. Four separate fictional reports were written after implementation and sealed before their first inference. No training or adjustment followed that run.

| Measure | Original 12 | Post-fix regression 12 | Fresh 4 |
|---|---:|---:|---:|
| Entity precision | 88.89% | 91.89% | 100% |
| Entity recall | 70.59% | 100% | 92.86% |
| Entity F1 | 78.69% | 95.77% | 96.30% |
| Arabic entity F1 | 47.83% | 93.94% | 94.74% |
| Arabic entity hits / expected | 11/31 | 31/31 | 9/10 |
| Condition spans | 11/17 | 17/17 | 4/4 |
| Conditions including status | 8/17 | 15/17 | 4/4 |
| Exact condition sets including status | 6/12 | 11/12 | 4/4 |
| Exact symptom sets including status | 9/12 | 12/12 | 3/4 |
| Correct assertions on matched entities | 45/48 | 66/68 | 13/13 |
| Exact lab rows | 17/18 | 16/18 | 4/4 |
| Native Arabic clinical narrative recovered | 0/3 | 3/3 | 2/2 |
| Text character edits after whitespace folding | 379/2337 | 2/2337 | 0/515 |
| Deterministic accepted IDs referenced | 64/64 | 83/83 | 17/17 |
| Qwen accepted IDs referenced | 58/64 | 83/83 | 17/17 |
| Deterministic scenes / estimated seconds | 47 / 532 | 67 / 683 | 18 / 183 |
| Qwen scenes / estimated seconds | 67 / 530 | 88 / 725 | 22 / 182 |
| Qwen fallback passages | 0/134 | 0/176 | 0/44 |
| Qwen endpoint wall time | 98.548 s | 137.205 s | 35.322 s |
| Document processing including extraction | 8.678 s | 12.304 s | 3.502 s |
| Total elapsed | 112.320 s | 153.041 s | 39.703 s |

The same CPU checkpoint and existing local Qwen service were used in a separate ASGI app. The demo uses CUDA. Times cover extraction, simulated fact review, a clean transcription control, understanding and both plans. They exclude manual review and video rendering. The regression elapsed time increased as more clinical facts reached narration. The longer run includes 42 additional Qwen calls. The two new runs shared a loaded checkpoint.

Entity scores use exact labeled spans and condition IDs. Assertion accuracy is conditional on a matched span. Exact sets include correctly empty reports. The pipeline combines the checkpoint with explicit rules. The original standalone checkpoint returned no Arabic spans, and the weights were unchanged. These new results measure the hybrid system.

## Completeness and remaining errors

Both modes delivered the same accepted patient facts in each case. Against the source, 83 of 88 eligible facts reached the regression stories and 17 of 18 reached the fresh stories. This denominator includes lab rows, dates, follow-up and nested anatomy. It excludes uncertain conditions, which intentionally stay out of narration. Seven of 12 regression reports and three of four fresh reports retained all eligible facts. The figures count facts, not sentences.

- **FINAL-07** recovered the Arabic text exactly. The gateway withheld the two-week duration because the sentence contains two symptoms and the association was ambiguous.
- **FINAL-09** recovered all clinical lines. OCR read Troponin I as Troponin |. The parser produced Troponin with the correct 29 ng/L and interval, but the exact analyte name failed. The reviewer withheld it. Strict matching counts this row as a miss for each field. Comparing only the printed numeric values and units in the corresponding rows gives 17/18 values and 18/18 units.
- **FINAL-11** recovered all text, including the historical infarction and follow-up. The two active conditions had unknown assertion status and stayed out of the story. The system correctly retained the historical condition as history.
- **FINAL-12** retained the OCR error ٤٦ instead of ٤٫٦. Numeric disagreement and possible missing decimal warnings were recorded. No separator was inserted. The simulated review withheld potassium, and both stories retained the other two tests.
- **FRESH-01** missed the negated vomiting mention (لا يوجد قيء) on both recovered and clean text. This is an extraction miss. FRESH-02 recovered its full Arabic narrative and preserved the historical cardiac condition.
- **FINAL-03, FINAL-08 and FINAL-09** contributed six extra anatomical spans in a spread phrase or headings. The gateway blocked unsupported associations.
- **FINAL-06 and FRESH-04** were genuine lab-only reports. Neither generated a diagnosis. FINAL-12 was a lab-only source with a numerical warning, so its page required review.

All 32 plans matched their exported JSON, source anchors and expected evidence IDs. The target lists matched the frozen semantic anatomy lists. All disease mechanism cards appeared in full in both languages. No unsupported diagnosis, causal association, treatment or invented measurement was identified in the delivered plans during engineering review. This check covers delivered text and identifiers, without examining rendered animations, speech or clinical correctness. Qwen still uses chart-like labels. Deterministic narration can repeat terms.

## Operational controls

- Native extraction checks invalid Unicode, presentation forms, fragmented Arabic, spatial word order and discrepancies between rendered ink bands and extracted lines. Suspicious pages use existing OCR. The page retains both candidate texts, OCR readings, selected method and warning codes. Selection is a draft decision. A clean score cannot establish that a document is complete.
- Decimal checks compare recognizer alternatives and flag vulnerable integer readings. A suspicious result requires an explicit decimal check or a correction. No clinical range is used to guess a value. Integer warnings can be false positives, and a decimal lost consistently across all readings can escape detection.
- The review interface shows an incomplete-extraction banner and lets reviewers compare the native layer with OCR. A page classified as a lab-only candidate still requires a source comparison. The reviewer must confirm every page and correct missing content. A changed transcription resets fact decisions and retains prior evidence in the audit history.
- The source-review endpoint accepts a revision, ordered page texts, source_checked and complete. The publication endpoint accepts the current revision and returns the deterministic 3D plan only after page review and resolution of all candidates. Every evaluation session returned HTTP 422 when publication was attempted before source review. The successful edited-review path was tested separately. Existing plan endpoints remain draft previews.
- Qwen is optional. The public route validates the entire plan against the anchored template. A failed passage or invalid plan triggers a complete deterministic fallback. The failure path was exercised in tests. The new runs had no observed fallback. Shortened disease mechanisms are no longer offered.

## Verification and artifacts

274 tests passed, including the existing 250 and 24 additional reliability tests. The only warning was the existing Starlette TestClient deprecation. Both local services responded after the demo restart. The restart cleared transient review sessions. No live review decisions were made.

[Original results](audit/final_evaluation/results.json) · [Regression results](audit/reliability/regression/results.json) · [Fresh results](audit/reliability/fresh/results.json) · [Fresh reference](audit/reliability/fresh/expected.json)

Each run has a video_plans directory containing both JSON plans per report. The fresh PDFs are in [reports](audit/reliability/fresh/reports/). The original reference and PDF hashes were verified before and after the run. The original results SHA-256 remained 3c6102300e2d1156697f5af508c509813509458fb2be572bf57ec0663843de99.

The frozen fresh reference SHA-256 is 494ed2df5078b471d92f49defa136bf0148520805be3a735aa3f7d87a2d56b51. The regression and fresh outputs are separate. The evaluation script refuses to overwrite results. Reproduce on a separate project copy with the sealed inputs and empty output locations.

    ./.venv/Scripts/python.exe -m scripts.verification.reliability_run

The sample consists of authored fictional reports and simulated reviewer decisions. The reference author also designed the cases. These scores cannot establish clinical accuracy or generalization to real reports.
