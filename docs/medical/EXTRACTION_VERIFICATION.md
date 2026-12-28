# MedStory extraction verification

**Decision for video planning — require human approval of each fact.** The extraction engine can populate a review screen with source-linked candidates. It cannot independently supply verified medical facts. In one fictional Arabic report the extracted potassium value differed from the printed value by a factor of ten. The warning and withheld comparison were visible in the live demo. A reviewer must resolve the value from the original image before any handoff.

The evaluation is a software check on fictional reports with author-specified annotations. **Fictional reports without independent clinical review do not establish clinical accuracy.** The evaluation was held out from development and training. It was not independently adjudicated.

## Preservation and parser fixes

The existing checkpoint, experimental configuration, OCR reader and ingestion code retain their pre-change SHA-256 hashes. The existing datasets and earlier evaluation results were preserved. No model training or generation work ran. The API reported experimental mode, epoch 4 and CUDA, with production readiness false.

The two bugs were reproduced before editing the parser. The [earlier OCR response](audit/ocr/live-sample.pdf.json) also contains both errors.

- Potassium 4.7 mmol/L 3.5 - 5.1 returned flag L and flag_conflict. The single-letter flag regex matched the L following a slash. Potassium 3.1 mmol/L Low also returned L instead of the explicit Low. Flag candidates inside a recognized unit are now excluded. Explicit L, Low, منخفض and ↓ still work.
- eGFR 43 mL/min/1.73 m2 returned ambiguous_numbers. The unit was identified correctly, but a slash check matched /1 and a second punctuation check matched .73. The initial slash-only fix failed three tests. Both checks now ignore recognized unit spans. A separate number after the unit or a slash between two measured numbers still requires review.

The [live native sample](audit/extraction_verification/sample.json) returned potassium 4.7 mmol/L with no explicit flag and a within comparison. eGFR returned 43 mL/min/1.73 m2 with no ambiguity and no available interval. The 14 new parser tests cover unit forms, real flags and genuine extra numbers. **155 passed in 59.24 seconds**, including all 141 prior tests. One existing Starlette TestClient deprecation warning was emitted.

## Data Engineering files

The project search found the existing condition catalog, the fictional bilingual review pack and project tests and documentation. No separate teammate vocabulary, anatomy map, functional test bundle or quality document was identifiable in the workspace. There was no new teammate material to integrate. Existing catalog anatomy is educational metadata. No mesh IDs were assigned. The draft bilingual records remain pending review.

## Frozen methodology

[Reference annotations](../data/extraction_verification/expected.json) · [Source cases](../scripts/verification/cases.py) · [Evaluation code](../scripts/verification/evaluate.py) · [Complete results](audit/extraction_verification/evaluation.json)

The 20 single-page PDFs are in data/extraction_verification, separate from the training, development and earlier integration data. There are five cases per condition, ten English native PDFs and ten Arabic scanned PDFs. Each report is labeled fictional. The set includes physical table columns, inline results, repeated measurements, missing results and intervals, historical and family mentions, uncertainty, negation, durations, pain ratings and out-of-order dates.

Before inference the reference and all PDF hashes were written and the rendered pages inspected. The evaluation verifies the reference hash and every PDF hash before calling the live API, then checks the reference again. The reference SHA-256 is ed061b0182c910578c3a833c710c48f04588c96150fdd1776cd7d5402999849e. It includes 113 entities, 22 lab rows and 22 dated lines. No extraction or OCR rules were adjusted after seeing the results.

The evaluator sent the PDFs to POST /v1/documents in experimental mode. The 20 requests took 8.25 seconds total, including upload, ingestion and inference. It checked all returned entity, laboratory, cell and event offsets against the exact returned text. It then sent the extracted pages to POST /v1/timeline. The API responses are archived per case in docs/audit/extraction_verification.

Entity matches require the exact case-sensitive phrase, label and condition ID within the same report. Source offsets are checked separately because PDF extraction and OCR can change whitespace. Assertion agreement is measured on matched entities, with a second end-to-end measure that also counts missed and extra spans. Precision uses predicted counts. Recall uses expected counts. F1 is the harmonic mean. Empty categories have no estimated score.

## Entity results

|Category|English matched / expected / predicted|English P / R / F1 %|Arabic matched / expected / predicted|Arabic P / R / F1 %|
|---|---:|---:|---:|---:|
|All entities|56 / 58 / 59|94.92 / 96.55 / 95.73|54 / 55 / 54|100 / 98.18 / 99.08|
|Conditions|10 / 10 / 10|100 / 100 / 100|10 / 10 / 10|100 / 100 / 100|
|Documented conditions|4 / 4 / 4|100 / 100 / 100|4 / 4 / 4|100 / 100 / 100|
|Symptoms|17 / 18 / 18|94.44 / 94.44 / 94.44|17 / 18 / 17|100 / 94.44 / 97.14|
|Body regions|8 / 8 / 9|88.89 / 100 / 94.12|8 / 8 / 8|100 / 100 / 100|
|Locations|7 / 8 / 8|87.50 / 87.50 / 87.50|8 / 8 / 8|100 / 100 / 100|
|Duration|9 / 9 / 9|100 / 100 / 100|9 / 9 / 9|100 / 100 / 100|
|Pain severity|4 / 4 / 4|100 / 100 / 100|2 / 2 / 2|100 / 100 / 100|
|Spread|1 / 1 / 1|100 / 100 / 100|0 / 0 / 0|No examples|
|Entities with correct assertion|56 / 58 / 59|94.92 / 96.55 / 95.73|53 / 55 / 54|98.15 / 96.36 / 97.25|

English had 3 extra spans and 2 missed spans. Arabic had no extras and 1 missed span. Matched assertion agreement was 56/56 English and 53/54 Arabic. All eight documented conditions were detected. No family, uncertain, historical or negated condition was promoted to documented. The Arabic set has no negated condition or spread example, so those categories remain untested in Arabic.

## Laboratory and timeline results

Values and units require the exact named test and printed string. Full rows require agreement on name, value, unit and interval, including missing fields. The measured-value denominator excludes the unavailable HbA1c in case 19. Matching a missing interval only checks that no interval was invented.

|Field|English matches / expected|Arabic matches / expected|
|---|---:|---:|
|Names|13/14|8/8|
|Measured values|13/13|7/8|
|Units including missing|13/14|7/8|
|Interval states and bounds|13/14|8/8|
|Complete rows|13/14|6/8|
|Dated lines with exact quote|13/13|9/9|

English full-row precision was 100%, recall 92.86%, F1 96.30%. Arabic full-row precision, recall and F1 were each 75%. Across both languages, 20/21 measured values and 19/22 complete rows matched. All eight Arabic reference intervals were absent. Arabic interval extraction with printed bounds was not evaluated.

The timeline recovered all 22 dated source lines and sorted them correctly within each report and across the combined request. No dates were assigned to undated text. These dates are text mentions with unconfirmed event meaning. The evaluation does not establish symptom onset dates or clinical chronology beyond the supplied text.

## Discrepancies and unsupported information

|Case|Finding|Impact|
|---|---|---|
|04 Arabic|The qualifier سابقة followed the condition. The assertion was unknown instead of historical.|A previous event needs explicit review.|
|05 English|The model added limb as both body region and location.|Two reference extras. The source does contain limb, so the reference may be incomplete.|
|07 English|Denies became a documented symptom. Nausea was correctly negated.|One unsupported symptom and a spurious observation.|
|12 Arabic|The printed potassium ٤٫٤ became ٤٤. The unit was retained.|A tenfold numeric error. The API supplied numeric_disagreement, confidence_unavailable and ocr_check.|
|13 English|Nocturia was missed. The duration remained as a separate span.|The observation was absent.|
|15 English|Flank was detected as a body region but missed as a location.|Pain lacked its site in the grouped observation.|
|16 Arabic|OCR dropped عطش while retaining منذ خمسة أيام.|The duration was left without its symptom.|
|18 Arabic|The percent sign was lost from the HbA1c result.|The number survived and the unit was null with missing_unit.|
|19 English|HbA1c unavailable did not produce a structured lab row.|Missing information was omitted. No result was invented.|

No predicted entity quote was absent from the original fictional source. This does not guarantee correct interpretation. Denies is a literal text match with an unsupported clinical label. The erroneous potassium is grounded in the OCR transcription but contradicts the source image. The timeline and condition checks found no invented dates or unsupported documented diseases. No video or explanation was generated for the evaluation.

## Review interface and handoff

The running Brave demo accepted the case 12 PDF with Arabic OCR. It displayed the original preview, transcription, documented condition, grouped symptom and the Labs table. The potassium row showed ٤٤ mmol/L, comparison unavailable and the three review warnings. The confirmation control remained available. An attempted click on the edit button was outside the visible viewport, so this run verified display and warnings only. The demo is still running on port 8012.

For a video handoff, require an explicit reviewer decision on each included condition, symptom, association, date and measurement. Keep the original page, quote and reviewed transcription linked. Block unconfirmed, negated, family and historical mentions from being presented as current diagnoses. Withhold unresolved or conflicting numbers and orphaned attributes. The current API returns candidate evidence and a review flag. The UI checkbox alone cannot establish that each individual item has been checked.

## Reproduce

Use the existing frozen files. The generation script refuses to overwrite the reference directory. Run the experimental server separately if it is not already running.

    .\.venv\Scripts\python.exe -m medstory.experimental
    .\.venv\Scripts\python.exe -X utf8 -m scripts.verification.evaluate
    .\.venv\Scripts\python.exe -m pytest -q --tb=short

The evaluator writes new responses to the extraction verification audit folder. Archive the folder before repeating with a different engine version.
