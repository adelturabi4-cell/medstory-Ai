# MedStory OCR engineering evaluation

The demo is running at http://127.0.0.1:8012/. The experimental model remains at weak-02 epoch 4. This work changed OCR and its evidence contract. It kept the native text path, model, training data and prior results. No training, LLM or RAG ran.

**141 tests passed in 57.21 seconds**, including the previous 127 and 14 OCR cases. One existing Starlette TestClient deprecation warning. The live service returned HTTP 200 for the demo, health and document requests. The original PDF and forced OCR both returned all five sample rows. The live API also flagged two failed readings from the final verification set. These are fictional scans and engineering checks.

## Why the lines and digits disappeared

The Arabic scan numbered 12 has three distinct horizontal ink bands. The original full-page OCR returned only one line. The missing condition is visible in the raster. The mean Tesseract confidence can be high for a partial page because omitted lines have no word confidences. Other scans dropped the first or last clinical line. The original two-scale choice ranked whole pages by confidence and word count. Those signals cannot establish coverage.

The English sample contains widely spaced table cells. On the identical raster, Tesseract automatic segmentation produced HbAic and CLS) o Shi where the table showed HbA1c and 3.5 - 5.1. Single-block segmentation recovered both strings but omitted a title. The new reader uses the page pass for surrounding text and the block pass for the table, with the original readings retained. The selected HbA1c word confidence was only 29.53/100. The API marks the result for review.

Windows OCR returned Arabic words from left to right in visual order. Reading the word positions from right to left for Arabic lines recovered the source order. The English pass handles separate Latin lines where the geometry agrees. On one mixed scan the full-page Arabic pass read ١٢, while the isolated line read ١٣. Both are available to the reviewer. The selected crop matched the source in that case. There is no spelling or digit substitution table.

## Method

The development set contains 16 pages from 14 archived fictional scanned reports and one forced rasterization of the sample PDF. The first fresh set has 12 separately generated images. After its mixed-language errors informed a revision, a second untouched verification set of ten images was generated. Each fresh set includes clean, skewed, noisy and faint scans. The source text, expected phrases and pixel hashes are recorded in each manifest. The final verification includes three English, three Arabic and four mixed reports.

CER and WER are total Levenshtein edits divided by reference Unicode characters and whitespace-delimited words, respectively. The scoring view uses NFC, removes directional format controls and collapses whitespace. It retains punctuation and digit differences. A missing line is a reference line for which no output line contains at least half of its words, counting multiplicities. This is a lexical coverage proxy. For example, an attached percent sign may count as a missed line even when the value was recovered. Entity recall uses exact label and text pairs from the unchanged hybrid extraction rules. Lab value accuracy requires a matching test kind and exact printed number. Full rows additionally require exact units and interval bounds. Missing units stay missing. These metrics do not establish clinical correctness.

Times are summed wall-clock OCR seconds for each run, including preprocessing and recognizer initialization, with images held in memory. They exclude PDF rendering, API overhead and NLP inference. The final development run shared the machine with regression tests. These are single runs, not a controlled throughput benchmark. OCR used CPU. The existing CUDA checkpoint was available for the live demo.

## Development comparison

93 reference lines, 2,376 characters, 391 words, 44 entities and 17 lab values.

|Configuration|CER %|WER %|Missing lines|Entities /44|Values /17|Rows /17|Seconds|
|---|---:|---:|---:|---:|---:|---:|---:|
|Original Tesseract two-scale|16.12|20.72|21|34|12|10|7.71|
|Tesseract auto|17.38|23.79|21|24|12|10|6.23|
|Single block|17.63|20.97|20|32|13|12|5.35|
|Sparse text|19.53|25.32|26|23|12|11|6.40|
|Arabic + English single block|17.72|21.23|19|32|13|11|2.95|
|144 DPI equivalent|19.40|25.58|26|26|13|12|2.04|
|288 DPI equivalent|19.40|24.30|22|25|13|11|5.86|
|Autocontrast|16.62|20.97|21|32|12|11|5.50|
|Median 3×3|18.56|24.30|22|31|13|11|7.45|
|Adaptive threshold, local mean|17.13|24.04|23|34|12|11|6.66|
|Tesseract best language files|8.84|15.09|14|36|13|10|11.79|
|Windows OCR visual order|28.58|40.92|3|29|7|6|3.54|
|Windows Arabic with logical order|12.46|22.76|4|37|11|8|2.55|
|Final hybrid reader|0.29|2.05|1|43|17|15|10.65|

The resolution tests resampled the original 216 DPI raster. They did not introduce new source detail. The final reader retained the existing rendering scale. The standalone Windows Arabic logical-order test included English pages, which explains some poor scores. The original development run missed nine Arabic entities and 17 Arabic lines by the lexical metric. The final reader recovered 34/34 Arabic entities and all 32 Arabic reference lines. The only remaining entity miss across the set is the English reference pain versus the extracted Chest pain. The sole line flagged missing is the sample page counter, whose spaces changed. The eGFR superscript and the Arabic percent sign remained unreadable on two other reports. The reader did not invent these units.

[Original output](audit/ocr/development-original.json) · [Final output](audit/ocr/development-final-production.json) · [Forced OCR response](audit/ocr/live-sample.pdf.json)

## Fresh scan results

|Set and reader|CER %|WER %|Missing lines|Entities|Values|Full rows|Seconds|
|---|---:|---:|---:|---:|---:|---:|---:|
|First set, original|22.91|26.78|9|33/46|7/12|7/12|2.94|
|First set, initial hybrid|0.83|3.83|1|43/46|11/12|10/12|7.61|
|First set, mixed-line revision, recheck|0.46|2.19|1|45/46|11/12|10/12|7.38|
|Final set, original|25.72|29.53|11|25/36|6/10|6/10|2.07|
|Final set, hybrid without deskew|0.35|2.01|0|35/36|8/10|8/10|5.04|
|Final set, hybrid with deskew|0.58|2.68|1|36/36|8/10|8/10|5.38|

Deskew recovered one more entity on the final set at the expense of a few character and layout errors. It uses an ink projection search and only rotates if the horizontal contrast gain passes a threshold. Boxes are mapped back to the original image. On the first set, deskew made no difference in entity or lab recovery. The final set took about 0.54 seconds per image versus 0.21 seconds originally.

|Final language|Entities before → after|Exact values before → after|CER before → after|
|---|---:|---:|---:|
|English|10/10 → 10/10|3/3 → 2/3|0% → 0.34%|
|Arabic|9/13 → 13/13|0/3 → 2/3|60.62% → 0.39%|
|Mixed|6/13 → 13/13|3/4 → 4/4|20.70% → 0.96%|

The English regression was a skewed HbA1c line read as HbAtc. The live API preserved the text, returned no fabricated lab and flagged unparsed_measurement. The noisy Arabic scan dropped the middle digit of ١١٦, leaving ١٦. Its live response marks numeric_disagreement and confidence_unavailable. The fourth mixed lab was printed as HbA1c 6.8 % and transcribed as HbA1c %6.8. The literal digits and unit were recovered with a unit_before_value flag. The first set still had a missed Arabic duration from a hamza difference and a faint HbAIc reading. The first-set recheck preceded the prefix unit change.

[First set](audit/ocr/fresh-manifest.json) · [Final set](audit/ocr/verification-manifest.json) · [Final output](audit/ocr/verification-production.json) · [English error](audit/ocr/live-verify-21-skew.png.json) · [Arabic error](audit/ocr/live-verify-24-noise.png.json)

## Evidence and limits

For scanned pages the API adds ocr_evidence with engine, angle, image dimensions, warnings and readings. Each reading stores raw_text, its own logical text and word evidence. A composite reading contains the joined lines and the individual recognizer outputs remain available. Word offsets refer to the reading's text, with null for unmapped words. Boxes are in pixels of the original raster or EXIF-oriented image. Native PDF boxes remain in PDF points. Windows OCR does not supply confidence scores. Null is retained for unavailable confidence and for composite page scores. Tesseract word scores remain available. All OCR labs require review and comparisons stay unavailable. Warnings are page-level, so a disagreement can also flag other rows on that page.

The results cover printed fictional scans. Unusual fonts, very faint digits, handwriting, complex tables, dense columns, extreme rotations and mixed direction within one phrase still need testing. Windows OCR language availability varies by machine. Tesseract is the fallback. Exact results depend on the installed Windows language packs, renderer and OS build. OCR errors can still produce plausible numbers. Confirm every measurement against the original.

## Reproduce

Use the repository virtual environment with the pinned Windows bindings in requirements.txt, installed ar-SA and en-US OCR languages, and existing assets/tessdata. Run from the workspace root. The bench refreshes only the corresponding OCR audit files.

    .\.venv\Scripts\python.exe -m scripts.ocr.bench original windows windows_rtl block auto sparse bilingual 144dpi 288dpi contrast median adaptive best
    .\.venv\Scripts\python.exe -m scripts.ocr.holdout original
    .\.venv\Scripts\python.exe -m scripts.ocr.verification
    .\.venv\Scripts\python.exe -m pytest -q --tb=short
    .\.venv\Scripts\python.exe -m medstory.experimental

For the final development results call scripts.ocr.bench.run(fixtures(),['production'],'development-final'). The benchmark-only best files are under tmp/ocr-best from the official Tesseract repository. SHA-256 for ara.traineddata is ab9d157d8e38ca00e7e39c7d5363a5239e053f5b0dbdb3167dde9d8124335896 and for eng.traineddata is 8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba. The application uses the original local assets. The initial hybrid results are archived and running the updated reader on the first set is a recheck.

[Windows OCR reference](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine) · [Tesseract model families](https://github.com/tesseract-ocr/tessdoc/blob/main/Data-Files.md) · [Tesseract best](https://github.com/tesseract-ocr/tessdata_best)
