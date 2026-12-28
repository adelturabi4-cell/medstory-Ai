# Inference decoder audit

The corrected 40-record synthetic pilot passed the project validator and the gold BIO round trip. All 141 source spans survived postprocessing. The earlier implementation dropped 63. No training was performed.

## Cause and changes

- `medstory/evidence.py` previously required neural symptom, location, body-region and duration candidates to fully match the baseline vocabulary. This excluded valid phrases such as “trouble speaking”, “behind the left ear”, “بالصدر” and “من مبارح”. The vocabulary now supplies a review flag. Every neural mention has `status=unverified_mention` and `review_required` in its flags. Exact source slices, confidence and context flags are retained.
- Spread requires an explicit movement phrase and destination. The new pattern accepts unfamiliar destinations and Arabic forms such as “وبمتد للفك”. The rating check recognizes an explicit intensity marker after a comma. The clause splitter no longer splits the initial waw in “وجع”. Dates and unrelated severity descriptions remain guarded.
- `raw_spans` converts BIO sequences into source candidates. `postprocess` checks source offsets, accepts eligible mentions and records safety exclusions with reasons. Only exact catalog matches receive condition IDs and educational anatomy. The public `decode` function returns accepted mentions.
- `medstory/engine.py` exposes optional internal diagnostics during prediction. API responses retain their existing structure. The API guide documents both review flags. The historical pilot and AI audit reports link to this update.
- `scripts/audit_decoder.py` compares raw and processed output on gold labels and on the existing synthetic checkpoint. `tests/test_decoder.py` adds 25 regression cases covering bilingual expressions, explicit ratings, safety exclusions, source integrity and all pilot offsets and condition IDs.

## Results

The project tokenizer and checkpoint vocabularies matched. Gold reconstruction recovered 60 Arabic, 53 English and 28 mixed-language annotations. The previous filter retained 78. The new decoder retained all 141, including 61 outside the baseline vocabulary. Two additional recovered ratings were “خفيف” and “٤/١٠”. Gold results measure reconstruction only.

| Input | Raw candidates | After processing | Exact matches before / after |
|---|---:|---:|---:|
| Gold BIO | 141 | 141 | 141 / 141 |
| Existing synthetic smoke checkpoint on CUDA | 271 | 121 | 1 / 1 |

The smoke model produced 109 unsupported condition candidates, 27 unsupported spread candidates and 14 unsupported ratings. All were excluded. Of the remaining 121, 120 were outside the baseline vocabulary. The sole exact match was a duration. Raw and processed micro F1 were 0.00485 and 0.00763 respectively. These are diagnostic counts over the entire fictional pilot, with no model selection or tuning. The checkpoint is unsuitable for reliable extraction.

## Remaining limitations

Source grounding does not establish correct labeling. The model can return fragments and unrelated words. Review flags are essential. Unfamiliar spread syntax, indirect ratings and complex negation remain difficult. The literal condition catalog limits alias coverage. The pilot lacks test examples for spread. The audit does not establish clinical accuracy.

## Verification

Run from the project root with the existing local encoder and synthetic checkpoint.

```powershell
.\.venv\Scripts\python.exe -m scripts.audit_decoder
.\.venv\Scripts\python.exe -m medstory validate --config configs/pilot.json
.\.venv\Scripts\python.exe -m pytest -q --tb=short
```

The validator completed successfully. The full suite passed 82 tests in 21.85 seconds. [Detailed comparison and rejection reasons](audit/decoder-comparison.json)
