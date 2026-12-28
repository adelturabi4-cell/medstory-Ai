# NHANES laboratory data · local statistical validation

The official [NCHS Data User Agreement](https://www.cdc.gov/nchs/policy/data-user-agreement.html) restricts public-use data to statistical analysis and reporting. Do not attempt identification, link identifiable data or investigate re-identification methods. The imported tables remain local and separate from clinical records, training and patient-facing services. The laboratory engine uses the official vocabulary and aggregate parser checks. Synthetic OCR fixtures use fictional values only.

## Release and counts

The [2017–2018 laboratory index](https://wwwn.cdc.gov/nchs/nhanes/Search/DataPage.aspx?Component=Laboratory&Cycle=2017-2018) supplies the eight requested J files. The [2017–March 2020 index](https://wwwn.cdc.gov/nchs/nhanes/Search/DataPage.aspx?Component=Laboratory&Cycle=2017-2020) describes a different release with overlapping participants. Only the requested J files were imported. [SSTROP_A](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/1999/DataFiles/SSTROP_A.htm) covers stored specimens from 1999–2004. No collection dates were assigned.

| File | Rows | Participants with a result | Result columns |
|---|---:|---:|---:|
| BIOPRO_J | 6,401 | 5,905 | 37 |
| GHB_J | 6,401 | 6,045 | 1 |
| GLU_J | 3,036 | 2,891 | 2 |
| ALB_CR_J | 7,936 | 7,632 | 5 |
| CBC_J | 8,366 | 7,528 | 21 |
| TCHOL_J | 7,435 | 6,738 | 2 |
| HDL_J | 7,435 | 6,738 | 2 |
| TRIGLY_J | 3,036 | 2,834 | 8 |
| SSTROP_A | 21,743 | 21,743 | 4 |

The 71,789 panel rows represent 30,109 distinct SEQN values. The J panels cover 8,366 participants and the surplus troponin release covers 21,743. Across 82 result columns there are 557,318 populated cells and 48,358 missing cells. Counts include alternate units and derived results. They do not represent independent assays. A stable SEQN hash assigns 21,019 participants to analysis, 4,518 to validation and 4,572 to test. Each participant always belongs to one partition. These are engineering partitions, not survey weights or population estimates.

## Conversion and checks

The [source manifest](../data/nhanes/sources.json) records all 18 official URLs and local SHA-256 hashes. XPT and HTML originals are under data/nhanes/raw. Compressed CSV tables under data/nhanes/statistical keep every source column, survey weights and comment codes. Missing values use a period. The [variable dictionary](../data/nhanes/variables.json) contains official titles, units, missing counts and code definitions. The [validation report](../data/nhanes/validation.json) records per-file results.

Pandas 2.3.3 decoded some all-zero SAS numeric fields as approximately 5.4e-79. The importer checked the transport record layout and verified all eight bytes before correcting each of 91,661 such fields, including comment codes. All table values passed exact CSV read-back. Missing counts were checked against the codebook where provided. Troponin T and I assay-specific flags remain attached. Imputed and unblinded results must be interpreted with their source flags. The importer adds no clinical reference ranges, diagnoses or dates.

The lab parser recognizes 28 selected source variables across the nine panels, including distinct troponin assays, serum and urine creatinine and fasting glucose. The [parser statistics](../data/nhanes/parser_statistics.json) cover 14,143 distinct field/value combinations. Each check used one value and the matching codebook unit without participant identifiers. These are format checks, not clinical performance estimates. The engine still uses literal matching and does not cover every source field or layout.

Three fictional PNG layouts under data/synthetic_labs are explicitly labeled. Tesseract and the report parser recovered all 12 expected lines exactly. These are synthetic OCR tests only. The source datasets supply structured measurements rather than patient report images.

## Reproduction

Run from the project root. The separate lab environment avoids changes to the model environment.

    python -m venv .venv-lab
    .\.venv-lab\Scripts\python.exe -m pip install -r requirements-lab.txt
    .\.venv-lab\Scripts\python.exe -m scripts.datasets.download_nhanes
    .\.venv-lab\Scripts\python.exe -m scripts.datasets.import_nhanes
    .\.venv-lab\Scripts\python.exe -m scripts.datasets.check_nhanes
    .\.venv\Scripts\python.exe -m scripts.datasets.ocr_labs
    .\.venv\Scripts\python.exe -m pytest -q tests/test_labs.py
