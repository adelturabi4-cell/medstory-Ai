# MedStory AI technical audit · 27 December 2026

## Decision — NO-GO for full training today

The synthetic pipeline passed engineering checks. The reviewed dataset is absent. The fictional fixture has no held-out pain severity or spread examples. Full training requires a validated, de-identified bilingual dataset and a review of split coverage. Clinical validity remains unmeasured.

## Why F1 was zero

The original checkpoint was reloaded on CUDA with the original fixture and matching SHA-256. The original run used 24 training records, six batches of four, accumulation two and **three optimizer updates**. The classifier starts randomly. The training split yielded 1 correct span out of 38 predictions for 82 gold spans (F1 0.0167). Validation yielded 0 correct out of 12 predictions for 17 gold spans. The historical test result was zero. This audit used training and validation for diagnosis and reserved test data from tuning.

Passing gold BIO tags through the same decoder and scorer recovered 82/82 training and 17/17 validation spans. A hand-calculated case with one true positive, one false positive and five misses returned precision 0.5, recall 1/6, micro F1 0.25 and macro F1 1/6. The observed failure is consistent with undertraining and a sparse, outside-label-heavy dataset. The experiment isolates the ability to learn with repeated updates. It does not quantify the individual contributions of imbalance and limited diversity.

Four new synthetic examples, two per language, one per condition, covered all seven labels. The actual pretrained encoder and production learning rates were used with one batch per update. The same examples were scored in evaluation mode. No checkpoint was promoted.

| Updates | Correct / predicted | Gold | Micro F1 | Training loss |
|---:|---:|---:|---:|---:|
| 0 | 3/116 | 19 | 0.0444 | — |
| 3 | 0/5 | 19 | 0 | 0.9301 |
| 10 | 0/0 | 19 | 0 | 0.6021 |
| 20 | 18/18 | 19 | 0.9730 | 0.2462 |
| 30 | 19/19 | 19 | 1.0000 | 0.0897 |

This is memorization only. The rules baseline on the revised synthetic training split matched 91 of 91 gold spans with 109 predictions (precision 0.835, recall 1.0, F1 0.910). The rules and examples share vocabulary. [Experiment measurements](audit/model-experiment.json) · [Dataset counts and baseline errors](audit/dataset-validation.json)

## Environment and architecture

Windows 11 x64, Python 3.13.17, PyTorch 2.6.0+cu124, Transformers 4.57.6. Driver 555.97 advertises CUDA 12.5. CUDA 12.4 BF16 and a backward pass succeeded on the RTX 4050 Laptop GPU (6,141 MiB). pip check passed. Three board samples during the short experiment peaked at 45% utilization and 2,705 MiB including other processes. PyTorch peak allocation was 774,791,168 bytes and peak reservation 1,128,267,776 bytes across the experiment and a 4×192 stress backward pass. These are sampled measurements, not sustained utilization estimates.

Every loaded encoder parameter matched its local safetensors tensor. The cased WordPiece vocabulary has 119,547 entries. The encoder uses six blocks, hidden size 768, with the top two trainable. A linear layer emits seven independent O/B/I triplets. Measured logits were [4,28,7,3]. Changing padded IDs preserved unmasked logits. CPU versus CUDA FP32 maximum absolute difference was 8.72e-7. The first trainable block parameter and classifier weights changed by maximum absolute amounts 0.000946 and 0.015319. A sampled frozen embedding row was identical. CPU training succeeded on the tiny model. Two uninterrupted epochs and a one-epoch save/resume followed by epoch two yielded identical CPU parameters. GPU determinism across machines remains untested.

## Findings and corrections

The [decoder follow-up](DECODER_AUDIT.md) supersedes the vocabulary restriction described in this historical audit.

- Accumulation previously averaged microbatch means regardless of label mass. Gradients now use the combined weighted denominator before clipping at 1.0. Padding, special tokens and context-only tokens use -100. The loss uses training-only capped inverse-square-root weights.
- Related bilingual scenarios could cross partitions. Optional template_id now joins patient groups transitively. The fixture marks related scenarios. Duplicate normalized examples within a group, duplicate JSON keys, invisible-only text and invalid token boundaries are rejected. UTF-8 with optional BOM is accepted. NFKC and case folding apply to duplicate comparison only. Original Arabic spelling, diacritics and offsets remain available.
- Checkpoints now record split membership, use the saved tokenizer for resume and lock the run directory. Missing encoder parameters, incompatible vocabulary size and pad IDs fail initialization. The original fixture is preserved alongside the historical smoke run.
- Added macro precision, recall and F1 across labels with support or predictions, separate Arabic, English and mixed counts, and bounded missed/spurious span references. Exact matching uses record, label and both offsets. Empty classes have zero support. The validation micro F1 selects checkpoints and drives optional early stopping.
- The neural decoder could label arbitrary text as a symptom or site. It now requires a supported literal expression for symptom, location, body region, duration and spread. This conservative filter limits recall for new phrases. Update the vocabulary with reviewed examples before training. Condition IDs require a full explicit catalog match. Pain ratings require pain context. Partial numeric matches and numeric confirmation flags received additional safeguards.

## Dataset validation

The revised 34-record UTF-8 synthetic fixture passed structural, offset, source, duplication and tokenizer checks. It contains 34 case IDs and 22 connected split units. The smoke configuration uses 20% each for validation and test. Group membership was disjoint. The report includes the exact IDs, BIO counts and SHA-256. The training split contains 353 tokens per head, including 330 outside tags for severity and 306 for spread.

| Split | Records | Arabic / English / mixed | Region / symptom / location / grade / duration / spread / condition |
|---|---:|---|---|
| Train | 25 | 11 / 13 / 1 | 18 / 21 / 18 / 8 / 12 / 7 / 7 |
| Validation | 5 | 3 / 2 / 0 | 2 / 2 / 2 / 0 / 0 / 0 / 5 |
| Test | 4 | 2 / 2 / 0 | 1 / 1 / 1 / 0 / 1 / 0 / 4 |

Each split includes all four named conditions. The fixture cannot assess held-out severity or spread. Real patient identity, near duplicates, semantic completeness and template provenance require team review. Use stable group_id across visits and translations, template_id across shared scenarios, and source_id for each original. Include negative controls, ambiguity, family history, negation, mixed language and multiple conditions. Check independent examples of each label and condition in both languages across partitions. Freeze the test membership before tuning.

## API and safety

57 tests passed in 18.57 seconds. The suite validates all seven routes against OpenAPI for success and malformed or incomplete requests, including method rejection on GET routes. It covers loopback Uvicorn, Arabic and English OCR, scanned and native PDFs, source offsets, chronology, missing and synthetic checkpoint gating, and constrained educational generation. The optional Ollama integration used mocks.

Ischemic stroke maps to brain, myocardial infarction to heart, CKD to kidneys and T2D to systemic glucose regulation. These are educational references. Condition mentions require explicit text. Symptom-only and lab-only cases produced no disease IDs. Source kind, page and offsets preserve attribution. Context flags are heuristic and can miss negation scope. OCR errors, ambiguous terms, incorrect supplied metadata and missed aliases remain possible. All extraction is unverified. The caller must verify source excerpts and clinical meaning. The tests establish behavior on the exercised examples only.

## Full-training procedure after dataset acceptance

Use version 2 JSON with synthetic=false at data/validated.json. Validate first and inspect coverage. Production uses seed 42, 15% validation and 15% test by connected group, AdamW weight decay 0.01, encoder LR 3e-5, head LR 5e-4, batch 4, accumulation 4, length 192, context 24, BF16 where available, five epochs maximum and patience two. These are starting settings. Select using validation only. Evaluate the locked test once after selection.

```powershell
.\.venv\Scripts\python.exe -m medstory validate --config configs/train.json
.\.venv\Scripts\python.exe -m medstory train --config configs/train.json
.\.venv\Scripts\python.exe -m medstory evaluate --run runs/production --split test
```

Repeat engineering checks with `python -m scripts.audit_model` and `python -m pytest -q` using the project virtual environment. The audit script requires the original local smoke checkpoint and CUDA. No full training was performed.
