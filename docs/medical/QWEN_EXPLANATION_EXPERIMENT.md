# MedStory Qwen explanation experiment

**Keep the template planner as the default.** The local experimental endpoint is available for review. Unconstrained model prose is unsuitable for direct release. The constrained version reliably selected source-linked alternatives on this small fictional suite. It has no independent clinical validation.

## Integration

The existing POST /v1/fact-reviews/{review_id}/video-plan, /understanding, fact review workflow and VideoPlan contract remain unchanged. The new opt-in endpoint is POST /v1/fact-reviews/{review_id}/experimental-explanations. The running service exposes the [API schema](openapi.json) and [interactive reference](http://127.0.0.1:8012/docs). The original [planner contract](VIDEO_PLANNING.md) still applies to the nested video_plan object.

Request after an individual fact review, using the current revision from GET /v1/verified-facts/{review_id}.

    {"revision":3,"mode":"constrained"}

The experimental route defaults to constrained. For a research comparison use mode free. Both modes apply identical release checks. Input accepts only revision and mode. The route rejects client-supplied facts, prompts and unsupported fields. The server reads the gateway snapshot and checks the revision again at completion. A missing review returns 404. A stale revision returns 409. An empty review or invalid input returns 422.

The data envelope contains schema_version, revision, mode, summary, video_plan, checks and review_status. The summary is an ordered list of patient-facing items with scene_id, patient_fact_ids, medical_evidence_ids, en and ar. It is assembled from the released scene narrations. It does not generate a second ungrounded summary. Every scene has its source references and evidence IDs. Empty arrays are explicit. The review status remains requires_review. The checks specify each scene and language, outcome, rejection reasons and latency. Raw model text is withheld from the API. The 3D team can consume data.video_plan with the existing renderer. The default demo remains on the existing planner.

## Model boundary

The running model is Qwen2.5-3B-Instruct Q4_K_M on the RTX 4050, via the local llama.cpp server on loopback port 8013. No training or checkpoint changes were made. The test used temperature zero, seed 17, a maximum of 256 generated tokens, and one call per scene and language. The model received only the relevant individually accepted facts, their assertion and approved associations, the relevant retrieved card excerpts and translations, and a deterministic comparison for a measurement. No full report, OCR reading, rejected fact, audit history, source document hash or user-supplied instruction enters the prompt.

Free mode constrains the JSON structure while allowing original prose. The output must contain both exact ID lists, a narration and a transition. Constrained mode additionally limits generation to complete, source-bound phrases and neutral transitions using llama.cpp grammar. It can select shorter approved explanations, alternate wording of symptoms and laboratory comparisons, and a transition appropriate to the scene. This measures the ability to compose within a controlled vocabulary. It cannot establish the safety of unrestricted generation.

The authoritative templates are rebuilt from accepted facts. The release check requires exact IDs, exact permitted wording, numeric tokens, units, qualifiers and assertion semantics. The independent replay checks scene metadata, source references, evidence, ordering, timing and summaries. Missing references never generate a numerical comparison. Unsupported wording, malformed JSON, duplicate keys, a truncated completion or an unavailable model causes per-language template fallback. The diagnostic keyword checks only flag selected issues. Safety rests on exact matching to the permitted complete phrases. A rejected paraphrase may be clinically reasonable. Rejection alone does not mean a hallucination.

## Results on the four existing fictional fixtures

The English multi-condition fixture covers type 2 diabetes and chronic kidney disease. The Arabic fixture contains myocardial infarction and a historical stroke. The stroke fixture has a recorded date and left-arm weakness. The laboratory-only fixture has two results, one without a reference interval. These isolated synthetic contract fixtures exercise the same planning logic without submitting a live human decision. There were 30 scenes and 60 language-specific drafts per run. The 214 pre-existing tests were preserved. The full suite passed **240 tests in 55.56 seconds**, including 26 new tests. The existing Starlette deprecation warning remains.

|Mode|Language|Accepted / 30|Fallback|Changed core text|Accepted transitions|Median ms per draft|Total inference seconds|
|---|---|---:|---:|---:|---:|---:|---:|
|Free|English|1|29|0|1|867.09|28.18|
|Free|Arabic|0|30|0|0|1023.68|34.48|
|Constrained, first pass|English|30|0|0|3|661.52|21.05|
|Constrained, first pass|Arabic|30|0|0|5|791.40|25.67|
|Constrained, shorter options|English|30|0|19|1|670.45|21.19|
|Constrained, shorter options|Arabic|30|0|14|6|774.40|25.00|

The first constrained run mostly repeated the original text. The second added short editorial alternatives for organ function and general mechanisms and presented shorter variants first. It changed 33 core narrations, with seven accepted transitions. The second run took 21.66 seconds for the 14-scene English fixture, 11.13 seconds for the Arabic fixture, 7.75 seconds for stroke and 5.71 seconds for laboratory-only. This is a synchronous experiment. The default planner remains preferable for a responsive demo. The measurements are single runs on the same fixtures. The second version is a development comparison and is not an independent generalization estimate.

The final constrained run retained the expected IDs and passed replay validation for all 60 outputs. No numeric, unit or grounding discrepancies were detected in the released plans. This is a verification result against the authored rules and source phrases, not clinical accuracy. Both free and constrained runs used real model inference. Only the constrained outputs use the finite set of pre-authored alternatives. No unsupported raw draft was released.

## What the free model got wrong

The [manual error notes](audit/explanations/observed-errors.json) identify at least nine English and nine Arabic drafts with unsupported content or incorrect interpretation, including one incomplete Arabic response. These are engineering observations, not an independently adjudicated rate. One English draft invented a threshold of 100 mg/dL. In Arabic, four numeric-token sequences differed from the template, including a changed eGFR denominator representation, and four lab drafts failed exact unit preservation. The numeric-token check also catches changes in test names and digit rendering. It is not a count of four changed measurements. The English eGFR draft performed a comparison despite missing bounds. The only accepted free draft retained the original English follow-up wording and added a transition. One Arabic draft failed to finish within the token budget.

Examples of the comparison:

|Case|Template or verified content|Raw free-text issue|Released result|
|---|---|---|---|
|English eGFR|43 mL/min/1.73 m2. No reference interval was provided.|“This is below the normal range, indicating kidney function is impaired.”|Original comparison unavailable.|
|English fasting glucose|92 mg/dL. No reference interval was provided.|“typically considered to be below 100 mg/dL.”|No invented threshold.|
|Arabic potassium|البوتاسيوم — 4.7 mmol/L|“نتيجة فحص كالسيوم” and a changed unit.|Potassium, original unit and bounds.|
|Arabic negation|ينفي التقرير وجود غثيان.|“تم تأكيد عدم وجود نعاس” changed nausea to sleepiness.|Original negated symptom.|
|English myocardial infarction|Only a documented condition.|Invented scar tissue and heart muscle hardening.|No patient-specific damage.|
|Arabic stroke|Weakness in the left arm for two days.|Substituted lower limbs and mixed Chinese characters into Arabic.|Left arm and two days preserved.|

Even when the free draft preserved printed digits, terms such as normal could introduce unsupported interpretations. Arabic fluency was less reliable. The model mixed languages, used incorrect anatomical terms and occasionally changed negated symptoms. The constrained version avoids these errors through restricted wording, at the cost of limited variation and no unrestricted medical explanation.

## Audit artifacts

- [Free drafts, templates and released text](audit/explanations/free-raw.json) · [Free metrics](audit/explanations/free-metrics.json)
- [First constrained drafts](audit/explanations/constrained-raw.json) · [First constrained metrics](audit/explanations/constrained-metrics.json)
- [Final constrained drafts](audit/explanations/constrained-v2-raw.json) · [Final metrics](audit/explanations/constrained-v2-metrics.json)
- [English diabetes and CKD](audit/explanations/english-constrained-v2-plan.json) · [Arabic myocardial infarction](audit/explanations/arabic-constrained-v2-plan.json) · [Stroke](audit/explanations/stroke-constrained-v2-plan.json) · [Labs only](audit/explanations/lab_only-constrained-v2-plan.json)

The raw files contain rejected text and are solely for engineering inspection. Use the plan files for integration. The original MedStory sample remains pending human review. The live service returned 422 for an empty review and rejected a request with client-supplied facts. The experimental endpoint was activated by restarting the API, which cleared temporary reviews. Both local services were healthy afterward.

To repeat the constrained comparison while keeping prior output, choose a new audit tag. This script runs only the known synthetic fixtures.

    .\.venv\Scripts\python.exe -X utf8 -m scripts.planning.evaluate_explanations constrained-repeat
    .\.venv\Scripts\python.exe -m pytest -q --tb=short

An independent bilingual medical review, new unseen cases and a latency check on the target demonstration hardware are still needed before enabling experimental narration by default.
