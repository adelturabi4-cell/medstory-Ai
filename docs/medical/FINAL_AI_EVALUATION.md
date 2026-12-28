# Final unseen report evaluation

**Decision — require source review before publishing a patient-specific video.** Both modes generated bilingual plans for all 12 reports. Three Arabic native PDFs lost their clinical narrative. A scan lost a decimal separator. The simulated reviewer withheld the incorrect value.

Fictional engineering evaluation. The same author wrote the reports and reference annotations. No independent clinical validation, training or production review decisions.

## Read the complete results

Choose a report for original text, expected and extracted facts, every error, full bilingual narration, scene instructions and source anchors. Open the [read-only preview](http://127.0.0.1:8012/?evaluation) or the [complete JSON](audit/final_evaluation/results.json).

| Report | Source | Entity hits | Accepted | Story scenes / s | Qwen scenes / s | Qwen wall s | Total s |
|---|---|---:|---:|---:|---:|---:|---:|
| [FINAL-01](audit/final_evaluation/reports/FINAL-01.md) | en native · [PDF](audit/final_evaluation/reports/FINAL-01.pdf) | 7/7 | 9 | 5 / 41 | 8 / 51 | 11.708 | 12.426 |
| [FINAL-02](audit/final_evaluation/reports/FINAL-02.md) | en scan · [PDF](audit/final_evaluation/reports/FINAL-02.pdf) | 6/6 | 8 | 7 / 70 | 9 / 69 | 13.007 | 14.735 |
| [FINAL-03](audit/final_evaluation/reports/FINAL-03.md) | en native · [PDF](audit/final_evaluation/reports/FINAL-03.pdf) | 8/8 | 9 | 6 / 67 | 7 / 72 | 11.473 | 11.839 |
| [FINAL-04](audit/final_evaluation/reports/FINAL-04.md) | en scan · [PDF](audit/final_evaluation/reports/FINAL-04.pdf) | 7/7 | 7 | 6 / 53 | 7 / 52 | 9.708 | 11.147 |
| [FINAL-05](audit/final_evaluation/reports/FINAL-05.md) | en native · [PDF](audit/final_evaluation/reports/FINAL-05.pdf) | 9/9 | 9 | 3 / 35 | 5 / 38 | 7.138 | 7.584 |
| [FINAL-06](audit/final_evaluation/reports/FINAL-06.md) | en scan · [PDF](audit/final_evaluation/reports/FINAL-06.pdf) | 0/0 | 3 | 3 / 43 | 6 / 48 | 8.683 | 10.087 |
| [FINAL-07](audit/final_evaluation/reports/FINAL-07.md) | ar native · [PDF](audit/final_evaluation/reports/FINAL-07.pdf) | 0/5 | 1 | 1 / 24 | 2 / 18 | 3.752 | 4.032 |
| [FINAL-08](audit/final_evaluation/reports/FINAL-08.md) | ar scan · [PDF](audit/final_evaluation/reports/FINAL-08.pdf) | 6/6 | 8 | 7 / 67 | 9 / 66 | 12.615 | 14.291 |
| [FINAL-09](audit/final_evaluation/reports/FINAL-09.md) | ar native · [PDF](audit/final_evaluation/reports/FINAL-09.pdf) | 0/7 | 1 | 1 / 23 | 2 / 18 | 3.078 | 3.372 |
| [FINAL-10](audit/final_evaluation/reports/FINAL-10.md) | ar scan · [PDF](audit/final_evaluation/reports/FINAL-10.pdf) | 5/6 | 6 | 5 / 51 | 6 / 47 | 8.525 | 9.831 |
| [FINAL-11](audit/final_evaluation/reports/FINAL-11.md) | ar native · [PDF](audit/final_evaluation/reports/FINAL-11.pdf) | 0/7 | 1 | 1 / 22 | 2 / 18 | 3.200 | 3.522 |
| [FINAL-12](audit/final_evaluation/reports/FINAL-12.md) | ar scan · [PDF](audit/final_evaluation/reports/FINAL-12.pdf) | 0/0 | 2 | 2 / 36 | 4 / 33 | 5.661 | 7.134 |

## Extraction

The experimental API combines neural proposals with literal rules. Entity scoring counts exact labeled phrases with expected condition ID. Assertions are scored separately. A dash means an undefined denominator. Empty reports count toward exact-set accuracy.

| Scope | Hits / gold | Predicted | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| All | 48/68 | 54 | 88.89% | 70.59% | 78.69% |
| English | 37/37 | 39 | 94.87% | 100.00% | 97.37% |
| Arabic | 11/31 | 15 | 73.33% | 35.48% | 47.83% |
| Native | 24/43 | 26 | 92.31% | 55.81% | 69.57% |
| Scanned | 24/25 | 28 | 85.71% | 96.00% | 90.57% |
| condition | 11/17 | 11 | 100.00% | 64.71% | 78.57% |
| symptom_type | 13/19 | 13 | 100.00% | 68.42% | 81.25% |
| duration | 9/12 | 9 | 100.00% | 75.00% | 85.71% |
| location | 6/8 | 9 | 66.67% | 75.00% | 70.59% |
| body_region | 6/8 | 9 | 66.67% | 75.00% | 70.59% |
| pain_severity | 2/3 | 2 | 100.00% | 66.67% | 80.00% |
| spread | 1/1 | 1 | 100.00% | 100.00% | 100.00% |
| All · clean transcription | 65/68 | 74 | 87.84% | 95.59% | 91.55% |
| English · clean transcription | 37/37 | 39 | 94.87% | 100.00% | 97.37% |
| Arabic · clean transcription | 28/31 | 35 | 80.00% | 90.32% | 84.85% |
| Native · clean transcription | 41/43 | 46 | 89.13% | 95.35% | 92.13% |
| Scanned · clean transcription | 24/25 | 28 | 85.71% | 96.00% | 90.57% |
| All · checkpoint only · ingested | 32/68 | 43 | 74.42% | 47.06% | 57.66% |
| All · checkpoint only · clean | 32/68 | 43 | 74.42% | 47.06% | 57.66% |
| English · checkpoint only · ingested | 32/37 | 43 | 74.42% | 86.49% | 80.00% |
| English · checkpoint only · clean | 32/37 | 43 | 74.42% | 86.49% | 80.00% |
| Arabic · checkpoint only · ingested | 0/31 | 0 | — | 0.00% | 0.00% |
| Arabic · checkpoint only · clean | 0/31 | 0 | — | 0.00% | 0.00% |
| Native · checkpoint only · ingested | 20/43 | 26 | 76.92% | 46.51% | 57.97% |
| Native · checkpoint only · clean | 20/43 | 26 | 76.92% | 46.51% | 57.97% |
| Scanned · checkpoint only · ingested | 12/25 | 17 | 70.59% | 48.00% | 57.14% |
| Scanned · checkpoint only · clean | 12/25 | 17 | 70.59% | 48.00% | 57.14% |

The checkpoint-only decoder returned no Arabic entities even on clean transcription. Arabic hits in the integrated system came from rules. Raw and decoded hit counts were identical on this set. See [neural traces](audit/final_evaluation/neural.json).

| Scope | Exact conditions | Exact symptoms | Correct assertions / matched | Lab values / rows | Units / rows | Ranges / rows | Exact rows |
|---|---:|---:|---:|---:|---:|---:|---:|
| All | 6/12 | 9/12 | 45/48 | 17/18 | 18/18 | 18/18 | 17/18 |
| English | 4/6 | 6/6 | 34/37 | 9/9 | 9/9 | 9/9 | 9/9 |
| Arabic | 2/6 | 3/6 | 11/11 | 8/9 | 9/9 | 9/9 | 8/9 |
| Native | 1/6 | 3/6 | 21/24 | 6/6 | 6/6 | 6/6 | 6/6 |
| Scanned | 5/6 | 6/6 | 24/24 | 11/12 | 12/12 | 12/12 | 11/12 |

Exact condition and symptom sets include assertion status, including correctly empty sets. The lab denominator includes missing intervals. All 18 names matched and there were no extra lab rows.

## Ingestion versus extraction

| Path | Character edits | CER | Word edits | WER |
|---|---:|---:|---:|---:|
| All | 379/2337 | 16.22% | 82/395 | 20.76% |
| English | 0/1330 | 0.00% | 0/212 | 0.00% |
| Arabic | 379/1007 | 37.64% | 82/183 | 44.81% |
| Native | 378/1324 | 28.55% | 81/225 | 36.00% |
| Scanned | 1/1013 | 0.10% | 1/170 | 0.59% |

Whitespace-folded Levenshtein distance against authored text. Native PDFs bypassed OCR. The native Arabic PDFs displayed correctly, but extracted Unicode contained presentation forms and corrupt glyphs. This result is specific to these generated PDFs and the native reader combination.

- The three native Arabic PDFs lost 19 expected entity spans. Clean input recovered 17. The two remaining misses in FINAL-11 were a shorter diabetes alias and an unrecognized prefixed historical infarction. The Arabic follow-up also disappeared from native text.
- FINAL-10 missed the suspected infarction even on clean input. The attached Arabic prefix is a possible boundary issue. Two heart-site candidates were unsupported as separate findings.
- FINAL-01 and FINAL-05 had three documented conditions returned as unknown. Their extraction matched the names but their assertions prevented acceptance.
- FINAL-03 produced two additional anatomical spans inside the spread phrase. These were scored as extras against the authored labels. FINAL-08 produced two extra kidney-site spans in the heading.
- FINAL-12 read ٤٫٦ as ٤٦. OCR evidence flagged numeric disagreement. The simulated reviewer withheld the value and clean transcription recovered it. No correction was made.

## Storytelling and Qwen

| Mode | Accepted IDs referenced | Scenes | Estimated seconds | Targeted scenes | Metadata issues |
|---|---:|---:|---:|---:|---:|
| template | 64/64 | 47 | 532 | 27 | 0 |
| qwen | 58/64 | 67 | 530 | 27 | 0 |

The story preserves every accepted ID. Qwen’s constrained route uses the original planner and loses six nested anatomy IDs, although their locations remain in narration. Both retain all expected evidence IDs for accepted facts. Semantic targets matched the frozen lists. This checks identifiers, not rendered meshes or animation quality.

No unsupported diagnosis, treatment, cause, invented value or other hallucination was identified in the final bilingual scenes during this engineering review. This finding applies to the delivered outputs. The review used source and evidence checks plus a reading of the text. There was no independent clinical review or audio playback.

The deterministic story is easier to follow. It introduces the report, groups related symptoms and spells out common units. Its closing can be generic and some phrases repeat. Qwen retains chart labels and abbreviations, and its shorter kidney and stroke explanations omit details. In both modes personalization is limited to accepted facts. Missing clinical context can leave a lab-only story even when the PDF contains a diagnosis.

Qwen completed 134 scene-language calls with 0 fallbacks. Total call time was 98.392 s. Endpoint wall time was 98.548 s. The measured run took 112.320 s including initialization, with 110.000 s summed per report. Times include the clean-input control. The separate checkpoint diagnostic took 3.121 s. Video durations are estimates.

## Per-report editorial notes

- **FINAL-01** The diabetes mention was found but marked unknown. Both plans leave it out. The story groups nausea and a ruled-out infarction in one negative sentence. Qwen starts with a date and separates those findings.
- **FINAL-02** Both retain swollen ankles, duration, absent vomiting and both labs. The story spells out the filtration unit. Qwen omits the long-term nature of kidney disease in both languages.
- **FINAL-03** Both preserve spread to the left arm and distinguish prior stroke from current infarction. The story repeats chest in both languages and lowercases the I in troponin. Qwen gives separate severity, location and spread labels.
- **FINAL-04** Both preserve the stroke, hand numbness and absent headache. The possible kidney condition stays out. Qwen’s English mechanism drops the explicit clot example. Arabic retains it.
- **FINAL-05** Both active conditions were marked unknown. The plans describe symptoms, potassium and follow-up but miss the clinical context. The story reads more smoothly than Qwen’s separate fields.
- **FINAL-06** Both present three lab results without inferring disease. Both correctly omit a creatinine comparison. The story reads units aloud and Qwen uses abbreviations.
- **FINAL-07** The readable Arabic text was corrupted in the native PDF text layer. Both plans cover HbA1c alone. Neither conveys diabetes, thirst, frequent urination or negated nausea.
- **FINAL-08** The heading yielded two unlinked kidney annotations. Both plans retain kidney disease, leg swelling, absent headache and both labs. Qwen omits the long-term aspect in both languages.
- **FINAL-09** The native text layer lost the infarction, pain details and absent shortness of breath. Both plans cover troponin alone. The story reads the unit aloud but leaves the subtype letter unexpanded.
- **FINAL-10** Both retain the stroke and left arm weakness. The suspected infarction was missed even on clean text. Neither presents it as confirmed. The English Qwen mechanism omits the clot example.
- **FINAL-11** Native extraction lost both active conditions, historical infarction, foot tingling and follow-up. Both plans cover creatinine alone. The original Arabic report is substantially more informative.
- **FINAL-12** OCR removed the decimal separator from potassium. Simulated review withheld the mismatched value. Both plans retain glucose and HbA1c without inventing a diagnosis.

## Reproduction and limits

Reference SHA-256 e0e2c9ed05b5fed0ac84731feedf66063ce7a041bede0e6bc63337895031f323. The [frozen reference](audit/final_evaluation/expected.json) contains PDF hashes, source annotations, criteria and target lists. The evaluator verifies the seal before and after inference. No exact full-text duplicates were found in the configured training source. This is not a near-duplicate or pretraining audit.

CPU checkpoint runs/weak-02/best with SHA-256 cef634342240ad935540ba946101c1e8f001428cd90cffa9a9bd3bb55b453381. Qwen used the existing local service. The test app owned its own in-memory review gateway. All decisions were simulated in that app.

Run from the project root on a separate copy of the frozen evaluation directory to preserve the first run.

    ./.venv/Scripts/python.exe -m scripts.verification.final_run
    ./.venv/Scripts/python.exe -m scripts.verification.final_diagnostics
    ./.venv/Scripts/python.exe -m scripts.verification.final_report

The sample is small and authored. Scanned PDFs are clean rasterizations. Review used exact reference knowledge and does not measure human reviewer accuracy. No changes to the model, parser, planner or frozen reports were made.
