# Medical Understanding and Video Planning — engineering results

The [local demo](http://127.0.0.1:8012/) and Qwen service on loopback port 8013 were both reachable in testing. The [integration contract](VIDEO_PLANNING.md) includes the request format and semantic target list. This is a fictional engineering evaluation. There is no independent clinical validation.

## Regression and safety checks

214 tests passed in 72.92 seconds, including the original 177 and 37 new planner tests. The single warning was the existing Starlette TestClient deprecation warning. No training was run. The DistilBERT checkpoint, OCR configuration, existing datasets and frozen results were preserved.

The tests exercised the four conditions in Arabic and English, multiple conditions in one report, laboratory-only plans, historical and negated mentions, accepted symptom attributes, missing ranges, qualified values and source dates. They checked that a stale revision, empty review, unlinked attribute, unsupported follow-up or client-supplied patient fact is rejected. A separate set of previously existing gateway tests checks that unresolved OCR readings cannot be accepted without explicit field review.

Eight deliberately altered, schema-valid scene variants were rejected. These changed patient IDs, evidence IDs, source references, numerical comparison, English or Arabic narration, on-screen text or anatomical targets. All eight malformed or unsafe model-order test cases used the template fallback. These are targeted adversarial tests, not estimates of real-world hallucination rates.

## Fictional contract fixtures

[Timings and counts](audit/planning/fixture-results.json) · [Model ordering results](audit/planning/local-selector-results.json)

The isolated unit fixtures exercise planner inputs without submitting any human verification on the running server. Each fixture is explicitly labeled as a test. The 30 template scenes passed 32 checks on printed measurements, units and available interval bounds across both languages. Every scene had patient references or medical evidence. Timings are single local runs in milliseconds with no network for the template path. Local runs include the Qwen service round trip and deterministic validation.

|Fixture|Scenes|Source cards|Template summary + plan ms|Local plan ms|Ordering result|
|---|---:|---:|---:|---:|---|
|English diabetes and CKD|14|8|6.688|927.021|Accepted|
|Arabic myocardial infarction, historical stroke|7|4|1.971|292.18|Accepted|
|English ischemic stroke|5|3|1.166|255.688|Template fallback|
|Laboratory only|4|2|1.127|218.937|Accepted|

The stroke ordering proposed indices 0, 1, 2, 4, 3. It moved the symptom before the mechanism. The validator rejected that sequence and restored the original plan. The other three responses kept the template order. Qwen has no authority to supply new facts or medical statements. The clinical and educational wording is deterministic.

## Hardware and inference

Windows, Intel Core i7-12700H, 14 cores and 20 logical processors, 16 GiB-class RAM, approximately 541 GB free disk at inspection. The Python 3.13.17 project environment uses PyTorch 2.6.0+cu124. The NVIDIA RTX 4050 Laptop GPU reported 6,141 MiB and driver 555.97. Both Qwen runs used the same verified 2,104,932,768-byte Q4_K_M model, 1,024-token context and one slot. CPU used four threads. Timings include local HTTP overhead for the probes and a fresh process for loading. The inference samples are short, nonmedical prompts.

|Measurement|CPU|GPU|
|---|---:|---:|
|Startup to ready|15.173 s|4.857 s|
|English probe|1.851 s|0.289 s|
|Arabic probe|1.137 s|0.111 s|
|Eight-scene ordering|3.573 s|0.399 s|
|Minimum sampled available system RAM|10 MiB|723 MiB|
|Whole-GPU baseline → peak|2,746 → 2,811 MiB|2,762 → 4,757 MiB|

The GPU run increased sampled whole-device use by 1,995 MiB while the extraction server was active. The figure includes other processes and is not per-process VRAM. The CPU test succeeded but left very little available RAM, so that process was stopped. The CUDA backend remains available. The English greeting ended in Arabic punctuation under a bilingual grammar. Arabic produced تحية طيبة! These outputs demonstrate inference, not medical reasoning quality.

[CPU results](audit/planning/benchmark-cpu.json) · [CUDA results](audit/planning/benchmark-cuda.json) · [GPU log](audit/planning/llama-cuda.log)

## Sample and limits

The live sample upload succeeded. The original PDF showed distinct condition, symptom, lab, date and follow-up candidates. The two unconfirmed conditions remained requires_review. The initial accepted list was empty, so both planning endpoints returned 422. The user requested that the sample remain pending. No decisions were submitted by the evaluation. The live sample plan and interactive post-approval preview remain pending. The final server restart cleared temporary sessions. A fresh upload confirmed zero accepted facts and HTTP 422 for both planning endpoints.

The source catalog has 21 entries. It is compact and covers selected named tests only. It does not supply a reference range when a source omits one. Unmapped medical terms may remain in their original language. The follow-up matcher recognizes only a small set of non-treatment instructions. A raw OCR or source transcription error can still matter if a reviewer accepts it. The service is local and its gateway sessions are transient. A reviewer must check the final text and any proposed animation before use. The plans are semantic instructions for a separate 3D renderer.
