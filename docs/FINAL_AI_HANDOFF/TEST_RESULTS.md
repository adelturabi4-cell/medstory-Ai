# Readiness tests

Final regression result **312 passed, zero failed**. The medical suite passed 274 tests in 80.14 seconds. The video suite passed 38 tests in 21.69 seconds, including the corrected fictional provider-failure fixtures. Each suite emitted one Starlette TestClient deprecation warning. The medical contract regression initially detected a stale OpenAPI file. Existing routes were compared before updating the snapshot and rerunning the suite.

| Check | Observed result |
|---|---|
| Medical health | Experimental epoch 4, CUDA, OCR ready |
| English native PDF | Native text, documented diagnosis, two laboratory results, matching source spans |
| Arabic scanned PDF | OCR, documented kidney condition, two laboratory results, numeric disagreement warning retained |
| Mixed-language PDF | Arabic clinical text and English laboratory names processed in mixed mode |
| PNG and JPEG | OCR found the fictional condition in both |
| Written symptoms | Separate source review, accepted pain facts and deterministic publication |
| Pain map | All 48 ID names matched the platform. All 48 English test phrases mapped correctly. Arabic, bilateral, multiple, unspecified, negated and historical cases were checked |
| Pain severity and spread | Explicit 6/10, three-day duration and radiation to the left foot extracted. The ambiguous isolated rating was withheld |
| Lab-only review | Empty pain result. Corrected 147 to 148 mg/dL, retained the original in history and excluded the rejected potassium value |
| Timeline | Two ISO dates sorted chronologically with the undated line last |
| Review guards | Stale decisions and publication rejected. Pending review blocked publication. Changed source and stale snapshot rejected by the live validation callback |
| Media guards | Missing fictional classification, missing review flags, changed narration and duplicate languages rejected. Unknown paths denied. Bearer guard returned 401 without credentials |
| Failed generation | A deliberately injected worker failure produced failed status and withheld media. A subsequent valid job completed independently |
| Playback | Full video and audio decode, embedded and sidecar subtitle validation, transcript and media hash checks, HTTP 206 byte range |
| Described audio | Local Piper orientation followed by the exact corresponding scene PCM in both languages. Unrequested languages returned 404 |

## Fresh jobs

| Case | Job time | Duration | Decoded frames | Cues | Evidence |
|---|---:|---:|---:|---:|---|
| English diabetes | 55.648 s | 60.667 s | 1,456 | 16 | [Manifest](fresh_manifest.json) · [Progress](progress.json) |
| Arabic kidney disease | 66.070 s | 110.792 s | 2,659 | 19 | [Manifest](arabic_manifest.json) · [Progress](arabic_progress.json) |

The final Both-language job finished in **109.991 seconds** and passed transcript comparison for both outputs. English had 1,454 frames and 16 cues over 60.583 seconds. Arabic had 2,142 frames and 17 cues over 89.250 seconds. The first test revealed an untranslated lower-back phrase and a Windows newline issue in the test comparator. The updated region vocabulary and normalized transcript comparison passed on a new job. See [both-language manifest](both_manifest.json) and [progress](both_progress.json).

The English job used a new fictional PDF and nine accepted facts. The Arabic job used a previously reviewed fictional input with eight accepted facts and newly generated media. Both tests used the real speech and renderer paths. Progress was measured from the job worker. Times include submission and validation, excluding document review and model startup. The original English job's Arabic companion wording was later updated to translate lower back. Use the current publication request for replay.

The medical checks used TestClient with the experimental checkpoint. The English job used the actual ASGI application through TestClient. The Arabic job used local HTTP on ports 18112 and 18114. A separate live validation test on 8012 used only the synthetic PDF and performed no speech requests. The temporary test servers stopped after verification.

Evidence includes [medical regression output](medical.log), [video regression output](video.log), [loopback results](loopback-results.json) and the [fictional examples](REQUEST_RESPONSE_EXAMPLES.json). The test harnesses are provided for reproducibility. They are not platform adapters.
