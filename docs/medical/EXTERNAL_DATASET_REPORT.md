# External dataset import · MedStory AI

## Decision

The 40-record pilot and 567-record candidate pool are unreviewed English patient forum posts. Both passed MedStory version 2 validation and local multilingual DistilBERT alignment. The pilot is a subset of the pool. Keep its held-out IDs out of any future training pool. No training or promotion occurred.

## Source and rights review

- [Ada Health Medical Case Report Corpus](https://github.com/adahealth/medical_case_report_corpus) provides English PMC open-access case reports with one BioC passage per document, entity offsets, relations, negation, cases, findings, factors and conditions. The repository mentions Creative Commons licenses and asks for paper citation. The release is pickled. A safe original-text JSON export with applicable article licenses is needed. No pickle was opened.
- [Hugging Face mirror](https://huggingface.co/datasets/malteos/medical-case-report-corpus) declares CC BY 3.0 and offers token-tag text with automatic Parquet conversion. Its displayed rows lack original character offsets and exact source whitespace. The mirror is a third-party distribution. No reconstruction or import was attempted.
- [PMC-Patients](https://github.com/pmc-patients/pmc-patients) offers downloadable JSON summaries keyed by PMID and patient UID, demographics and citation-derived retrieval labels. The repository permits downloading without a data agreement. The reviewed documentation did not establish a blanket redistribution license for article text. The retrieval labels provide no symptom offsets. No download.
- [CADECv2 by Xiang Dai, CSIRO, 2024, version 4](https://doi.org/10.25919/3v5b-k950) contains English forum posts about adverse drug events. [Official file metadata](https://data.csiro.au/dap/ws/v2/collections/62387/data) identifies public access and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Copyright CSIRO 2024. MedStory adapted a subset by selecting posts and converting contiguous source annotations to its own schema. Preserve this attribution, license link and change description with any permitted redistribution. Keep the raw and processed data local during review.

## Actual import

The single official archive was 3,103,851 bytes. SHA-256 is pinned in the converter. It contains 3,548 text/annotation pairs. The converter reads ZIP members directly, preserving UTF-8 text and original code-point offsets. Source IDs resolve to data/txt/{source_id}.txt and data/ann/{source_id}.ann. No repository code was executed.

The source contained 23,538 ADR, 4,995 Drug, 2,142 Symptom, 1,577 Disease and 361 Finding annotations. The converter excluded 2,632 discontinuous annotations, 247 mismatched offsets and 28,902 unmapped annotations. One normalized duplicate record was removed. No accepted record failed token alignment. A conservative expression list selects symptom-like Symptom and Finding spans. Disease and BioC condition spans require an exact catalog match. ADR, Drug, factors, broad findings and relations are excluded. No anatomy, severity, duration or spread labels were inferred. Omitted spans need review before supervised use because unlabeled tokens become O labels.

| Condition | Literal records scanned | Accepted records | Pilot records |
|---|---:|---:|---:|
| Ischemic stroke | 0 | 0 | 0 |
| Myocardial infarction | 55 | 10 | 10 |
| Chronic kidney disease | 0 | 0 | 0 |
| Type 2 diabetes | 1 | 0 | 0 |

These counts describe wording, including possible or historical references. The diabetes mention lacked a matching source annotation. The pilot includes all ten compatible heart-attack records and 30 additional symptom records selected by stable ID hash. All records are English originals. No translation was used.

| Dataset | Train / validation / test | Symptom spans | Condition spans |
|---|---|---:|---:|
| Pilot | 28 / 6 / 6 | 43 | 11 |
| Pool | 397 / 85 / 85 | 819 | 11 |

The pilot has 29/6/8 symptom spans and 8/2/1 condition spans across those splits. Five target labels have zero support. The local validator checked exact evidence, duplicate text, group isolation and WordPiece alignment. Each post has a distinct source and group. The archive provides no reliable author or template identifiers. Independence across authors, paraphrases and related posts remains unverified. The pool partition is a separate coverage check, not a training assignment. Before any training, lock evaluation groups and review missing annotations, near duplicates and language coverage.

## Reproduction

Use the existing venv from the workspace root. The archive is already present. Run the first command only to retrieve it again. The converter verifies its checksum and validates both outputs through the project's prepare function. The CLI validation and two importer tests passed.

```powershell
.\.venv\Scripts\python.exe -m scripts.datasets.download_cadec
.\.venv\Scripts\python.exe -m scripts.datasets.import_real
.\.venv\Scripts\python.exe -m medstory validate --config data/external/config.json
.\.venv\Scripts\python.exe -m pytest -q tests/test_external_import.py
```

For a separately authorized English BioC JSON export use `python -m scripts.datasets.import_real --bioc path/to/export.json --license-reference "verified source and license"`. The converter expects documents, passages, original text, passage offsets and single-location annotations. It groups passages by document and subtracts the passage base offset. Outputs go under data/external/bioc. The license argument records provenance and requires human verification. This path was tested with a small fixture only.

[Pilot](../data/external/real_pilot.json) · [Candidate pool](../data/external/candidate_real.json) · [Hashes, split IDs and coverage](../data/external/import_report.json)
