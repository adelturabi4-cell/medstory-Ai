# Verification report · 27 December 2026

**46 tests passed in 13.67 seconds** on the final source, with zero failures and zero skips. All training and patient-like test inputs were synthetic. Production training has not run.

## Environment

- Windows 11 Pro x64, build 26300. Intel Core i7-12700H, 14 cores and 20 threads, about 16 GB usable RAM.
- NVIDIA GeForce RTX 4050 Laptop GPU, 6,141 MiB VRAM, compute capability 8.9, driver 555.97. The driver reported CUDA capability 12.5. The installed PyTorch runtime uses CUDA 12.4. A real GPU tensor multiplication and backward pass succeeded.
- Python 3.13.17 in `.venv`. PyTorch 2.6.0+cu124, Transformers 4.57.6, FastAPI 0.168.5, PyMuPDF 1.26.7, Pillow 12.1.1 and Tesseract 5.5.4 via tesserocr 2.13.0.
- `pip check` found no broken requirements. Asset verification passed for all five pretrained encoder/tokenizer files and both OCR language files. The multilingual encoder was pinned to revision `45c032ab32cc946ad88a166f7cb282f58c753c2e`.

## Synthetic GPU smoke run

```powershell
.\.venv\Scripts\python.exe -m medstory train --config configs/smoke.json --device cuda
.\.venv\Scripts\python.exe -m medstory evaluate --run runs/smoke --split validation
.\.venv\Scripts\python.exe -m medstory evaluate --run runs/smoke --split test
```

The existing run is preserved. For a fresh run change the output directory and use that directory in evaluation commands.

| Check | Observed |
|---|---|
| Partition sizes | 24 training, 5 validation, 5 test records in independent groups |
| Registered names | Each condition had 2 training, 1 validation and 1 test mention |
| Parameters | 134,750,229 total and 14,191,893 trainable |
| Optimization | 1 epoch, BF16 on CUDA, batch 4, 2 batches per optimizer step |
| Mean training loss | 1.053305 |
| Peak PyTorch allocated GPU memory | 773,240,832 bytes on these short examples. Excludes driver, display and allocator overhead |
| Checkpoint | `runs/smoke/epoch-0001` saved and reloaded, with a synthetic-only readiness flag |

| Exact-span micro F1 | Validation, 17 gold spans | Test, 11 gold spans |
|---|---:|---:|
| One-epoch custom model | 0.000 | 0.000 |
| Rules baseline | 0.895 | 1.000 |

The smoke model found **zero exact matches**. The rules were developed alongside the fixtures. These tiny sets cannot estimate real-world accuracy. Several labels have no held-out examples. Do not present either output as a validated finding. See [raw measurements, counts and breakdowns](smoke-results.json). The final GPU inference check verified source slices and the absence of condition IDs for symptom-only and lab-only examples.

## Tested behavior

- Schema consistency, rejected invalid offsets and labels, group isolation, synthetic/real separation, per-condition coverage and alignment across window boundaries. Loss excludes ignored positions.
- Tiny CPU model initialization, parameter updates, save/load equivalence, second-epoch resume and rejection of changed data. Real encoder training and CUDA reload used the separate smoke run above.
- All four conditions in Arabic and English. No disease assignment from isolated symptoms, measurements or unspecified disease subtypes. Negation, family history, uncertainty and unrelated severity checks.
- Native multipage PDF processing, actual Arabic and English OCR on generated images and scanned PDFs, dates, offsets, source kinds and invalid uploads.
- Uvicorn started on a temporary loopback port and answered health and symptom requests. It was stopped after verification. Additional ASGI tests covered all seven routes, invalid requests, missing and incompatible checkpoints, synthetic isolation and matching OpenAPI output.
- Confirmed-excerpt template scripts, sourced definitions, disabled language model, accepted and rejected structured plans using a mocked local Ollama response. No Ollama runtime or Qwen weights were installed. Performance with a real generative model remains unverified.

## Repeat checks

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/probe.py
.\.venv\Scripts\python.exe scripts/assets.py encoder --check
.\.venv\Scripts\python.exe scripts/assets.py tessdata --check
.\.venv\Scripts\python.exe -m pytest -q
```
