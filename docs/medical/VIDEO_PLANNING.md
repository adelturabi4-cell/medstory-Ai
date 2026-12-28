# MedStory bilingual planning contract v1

The local demo runs at http://127.0.0.1:8012/. The interactive contract is available at http://127.0.0.1:8012/docs. The planner produces a storyboard for review. It does not render a video or provide a clinical assessment.

## Frontend workflow

1. Upload a fictional PDF or image to POST /v1/documents with multipart fields source_id, mode=experimental, language and fact_review=true.
2. Use the returned data.review_id to open GET /v1/fact-reviews/{review_id}. Ask the reviewer to check the original image and approve each fact separately. See [Verified Facts](VERIFIED_FACTS.md). Explicit follow-up instructions and unambiguous printed dates are separate review candidates. These require their own decisions. A date is a printed date, with no inferred onset or collection meaning.
3. Retrieve GET /v1/verified-facts/{review_id}. Use its current revision. The planner reads that service directly. It never consumes caller-provided facts, raw reports, OCR text or rejected candidates.
4. Call POST /v1/fact-reviews/{review_id}/understanding and POST /v1/fact-reviews/{review_id}/video-plan. Both accept the following JSON. The summary always uses deterministic templates. The default strategy is template.

    {"revision":3,"strategy":"template"}

For optional local ordering, use the following request to the video-plan endpoint.

    {"revision":3,"strategy":"local"}

A successful response is wrapped in the existing ok, mode, data, error and notice envelope. The data field has schema_version 1.0 and the revision. A missing or expired review returns 404. A stale revision returns 409. A request with no accepted facts, unknown fields, incompatible measurements or unsupported evidence returns 422. The server checks the revision both before and after planning. If an accepted fact changes, refresh the snapshot and request a new plan. All requests use the local transient review ID. Do not publish it or persist it in a shared document.

The Summary tab shows the accepted patient summary. The Scenes tab previews one scene at a time, with an English/Arabic switch, source references and semantic targets. The checkbox for local ordering is optional. The JSON export retains both the review and its generated output. For patient-specific planning use video-plan. The old video-script endpoints have separate contracts.

## Data contract for the 3D team

The understanding response contains bilingual summary, ordered statements, referenced evidence cards, limitations and review_status. Video plan data contains strategy, fallback_reason, ordered scenes, evidence and review_status. The schema is available in [OpenAPI](openapi.json). Examples below use isolated fictional fixtures. They do not establish that a human reviewed a live report.

[English two-condition plan](audit/planning/english-local-fixture.json) · [Arabic plan](audit/planning/arabic-local-fixture.json) · [Stroke plan](audit/planning/stroke-local-fixture.json) · [Laboratory-only plan](audit/planning/lab_only-local-fixture.json) · [Summary plus plan](audit/planning/english-fixture.json)

|Field|Meaning|
|---|---|
|scene_id|Unique ordered identifier within the plan, such as scene-01. Pair with review ID and revision for caching.|
|scene_type|date, documented_condition, organ_function, disease_mechanism, symptom, history, negation, laboratory, lab_education or follow_up.|
|title, on_screen_text|Objects with en and ar strings. Render Arabic right-to-left and preserve the printed number and unit order.|
|narration_en, narration_ar|Bilingual script text. General explanations and patient statements appear in separate scenes.|
|duration_seconds|Estimated reading time based on the longer language. Re-time to actual audio when available.|
|anatomical_targets|Semantic intent only. Empty arrays indicate text cards. Resolve against the 3D team's own asset catalog.|
|camera_instructions|static_card or focus_semantic_targets.|
|animation_instructions|show_text, highlight_targets, illustrate_normal_function or illustrate_general_mechanism.|
|patient_fact_ids, source_references|Accepted fact IDs paired with page, character offsets, source ID, original file hash and method. Offsets refer to the original extracted text, including the earlier OCR reading if corrected.|
|medical_evidence_ids|Stable references into evidence. Entries contain the publisher, URL, excerpt, captured line locator, and bilingual explanation.|
|comparison|For a lab, above, below, within or unavailable. Otherwise null.|
|review_status|requires_review. Review generated educational material before any patient use.|

Semantic targets include pancreas, bloodstream, cells, kidneys, nephrons, brain, cerebral_arteries, heart, coronary_arteries, myocardium and red_blood_cells. They do not encode a patient-specific lesion, anatomical damage or real mesh identifiers. General disease animation only follows an accepted documented condition. Historical and negated facts use text cards, with their status explicit. A laboratory-only plan cannot introduce a disease.

## Safety and retrieval

The pinned [local evidence catalog](../medstory/knowledge/medical_v1.json) contains 21 bilingual cards. The retrieval keys are exact condition IDs plus definition, function or mechanism, and lab keys from the existing named-test catalog. No fuzzy nearest-disease guess or remote query is used. The loader verifies a pinned SHA-256 and allowed hosts. Evidence snippets are short source excerpts, with line locators from the retrieved pages. The explanations are authored translations and summaries awaiting clinical review.

For measured values the planner retains printed digits, decimal separators, units and interval bounds. A missing interval produces no comparison. Qualified values such as <4.2 retain their qualifier without a comparison. Unresolved facts stay in the review. They never enter the plan. Supported follow-up wording is restricted to explicit, matched non-treatment instructions. Unrecognized vocabulary can remain in the original language. The understanding response flags untranslated source phrases. General mechanisms do not establish the cause of a particular symptom.

The model receives only scene categories and indices. It can propose an order but cannot author a medical claim. Only eligible ordering changes are accepted. A malformed, missing, duplicate or unsupported order triggers template_fallback. The output validator replays the deterministic scene templates and compares every field, source anchor and evidence card. A schema-valid replacement with an invented diagnosis or fabricated source still fails. Reviewers must still check the accepted facts and the educational text.

## Local model and reproduction

The official Qwen2.5-3B-Instruct Q4_K_M GGUF was verified at SHA-256 626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d. The runtime is a pinned llama.cpp b13729 Windows package. The model runs separately on 127.0.0.1:8013. The portable files are outside the Python environment. Use only the loopback interface and fictional material. No paid inference service is required.

    .\.venv\Scripts\python.exe -m scripts.planning.download_model
    .\.venv\Scripts\python.exe -m scripts.planning.download_runtime
    .\.venv\Scripts\python.exe -m scripts.planning.benchmark cuda --keep
    .\.venv\Scripts\python.exe -m medstory.experimental
    .\.venv\Scripts\python.exe -m scripts.planning.fixtures
    .\.venv\Scripts\python.exe -m pytest -q --tb=short

Use separate terminals for the two services. The benchmark starts a local model process and keeps it running only with --keep. Stop it with Ctrl+C. The CPU option is available, but the measured RAM pressure makes it unsuitable for concurrent use on this machine. The read-only sample verification command prompts for the active human-reviewed ID and never submits a decision.

    .\.venv\Scripts\python.exe -m scripts.planning.reviewed_sample

[Qwen distribution](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF) · [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b13729) · [NIDDK diabetes](https://www.niddk.nih.gov/health-information/diabetes/overview/what-is-diabetes/type-2-diabetes) · [NIDDK kidney disease](https://www.niddk.nih.gov/health-information/kidney-disease/chronic-kidney-disease-ckd/what-is-chronic-kidney-disease) · [NHLBI stroke](https://www.nhlbi.nih.gov/health/stroke) · [CDC heart attack](https://www.cdc.gov/heart-disease/about/heart-attack.html)
