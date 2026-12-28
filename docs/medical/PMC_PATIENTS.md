# PMC-Patients integration and review guide

## Source and permitted use

PMC-Patients by Zhengyun Zhao and colleagues, original 167,034-summary release. The [repository](https://github.com/pmc-patients/pmc-patients) links [Figshare](https://doi.org/10.6084/m9.figshare.24504115.v1) and the [author dataset card](https://huggingface.co/datasets/zhengyun21/PMC-Patients). The author card specifies [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The Figshare API license field was empty. The author card supplied the license. The later V2 release was excluded. The [paper](https://arxiv.org/abs/2202.13876) describes extraction from PMC open-access articles and citation-derived retrieval links.

The local PMC and combined outputs are for noncommercial review. For redistribution, retain attribution, source links, change descriptions and applicable notices, and apply the same license to adaptations of PMC material. The CADECv2 subset retains its [CSIRO 2024 CC BY 4.0 attribution](https://doi.org/10.25919/3v5b-k950). Commercial use requires separate permission for the PMC material. The combined data is kept local.

Downloaded file 43050394, 195,116,158 bytes, MD5 d8c6f138319e9a5f8ee12acdc42b6062, verified against [release metadata](https://api.figshare.com/v2/articles/24504115). Only the patient summary archive was downloaded. Its single JSON member was streamed directly. No archive paths were extracted and no repository code was executed.

## Coverage

The scan matched the case summary text only. Counts overlap. A condition mention can be negated, hypothetical, historical or about another person. These are candidate records for review.

| Condition | Literal matches | Eligible after excluding bare MI | Selected |
|---|---:|---:|---:|
| Ischemic stroke | 1,583 | 1,583 | 1,000 |
| Myocardial infarction | 3,725 | 3,201 | 1,044 |
| Chronic kidney disease | 2,277 | 2,277 | 1,009 |
| Type 2 diabetes | 4,380 | 4,380 | 1,141 |

494 records contained only ambiguous MI as a target mention. Two summaries exceeded the schema length limit. Selection favors explicit symptoms and mentions without nearby qualifying cues, then uses a stable patient UID hash. A record can satisfy multiple targets. Selection stops when each target has at least 1,000 records. Counts above the target reflect overlapping conditions.

| Label | PMC automatic | Combined |
|---|---:|---:|
| body_region | 4,597 | 4,630 |
| symptom_type | 16,147 | 16,952 |
| location | 4,630 | 4,630 |
| pain_severity | 440 | 440 |
| duration | 2,110 | 2,110 |
| spread | 88 | 88 |
| condition | 5,484 | 5,492 |

The 3,740 PMC records come from 3,674 PMID groups. The combined file adds 555 CADEC records, preserving the original source-derived annotations. Twelve CADEC pilot validation and test IDs are reserved outside the pool. The combined dataset contains 4,295 English records in 4,229 groups. The combined partition has 3,008 training, 646 validation and 641 test records. Each contains all seven labels and all four conditions. There are only eight test spread spans. No Arabic records or translations were included.

## Review and verification

The original text of every selected summary matched its indexed source. All 33,496 automatic annotations have review entries. The source provides retrieval relationships rather than entity-level gold spans. Those relationships were excluded. The review file contains one JSON object per record with PMID, patient UID, title, source path, PubMed link and all proposed spans. Each span carries its original Unicode offsets, review status, and nearby negation, uncertainty and history cues. These cues are hints, and the reviewer must establish scope and subject from the original text.

Review every proposed label, particularly symptom modifiers, family history, historical and negated condition mentions, and missing labels. A nearby anatomical phrase or time expression can concern a different event. Some pain ratings or spread phrases can be missed by the rules. Absence of a label cannot establish clinical absence. The candidate files are unsuitable for direct supervised training until the annotations are reviewed and authorized.

Exact normalized duplicate checks and a 12-word overlap screen were applied across the combined pool. The screen rejects records with at least three matching shingles and at least 65% overlap with previously retained text. It cannot establish identity across different articles or detect all paraphrases. PMID groups keep cases in one article together. The two dataset views share a fixed group assignment. The earlier independent partitions moved 1,740 records between views, so the combined partition now determines both manifests. The optional split_manifest configuration checks full group coverage and prevents template families crossing partitions. Existing configurations retain their default splitting behavior.

## Reproduction

Run from the workspace root using the existing virtual environment and local encoder. The CADEC pool and its pilot report are prerequisites. If absent, run the commands in [the CADEC report](EXTERNAL_DATASET_REPORT.md) first.

```powershell
.\.venv\Scripts\python.exe -m scripts.datasets.download_pmc
.\.venv\Scripts\python.exe -m scripts.datasets.scan_pmc
.\.venv\Scripts\python.exe -m scripts.datasets.import_pmc
.\.venv\Scripts\python.exe -m scripts.datasets.check_pmc
.\.venv\Scripts\python.exe -m medstory validate --config data/external/pmc_config.json
.\.venv\Scripts\python.exe -m medstory validate --config data/external/combined_config.json
.\.venv\Scripts\python.exe -m pytest -q
```

The downloader verifies the pinned archive. The scan creates a local JSONL index under data/external/raw. The importer produces both views and validates using the actual MedStory prepare function, including the local DistilBERT tokenizer and exact token boundaries. The independent check compares source strings, review spans and group ownership. No model training or promotion is part of these commands.

[PMC candidates](../data/external/pmc_candidates.json) · [Combined candidates](../data/external/combined_candidates.json) · [Review queue](../data/external/pmc_review.jsonl) · [Coverage and split IDs](../data/external/pmc_report.json) · [Independent checks](../data/external/pmc_checks.json)
