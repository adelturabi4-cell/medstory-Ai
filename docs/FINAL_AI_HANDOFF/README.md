# MedStory AI standalone handoff

The medical service and multimedia engine run independently. This handoff covers the competition MVP with fictional inputs. The platform is still read-only in this stage.

## Start here

1. Read [startup commands](STARTUP_COMMANDS.md) and confirm the routes on the running processes.
2. Check [platform compatibility](PLATFORM_COMPATIBILITY.md) for the 20 AI-facing capabilities and integration gaps.
3. Use the [API contract](API_CONTRACT.md), [medical OpenAPI](medical-openapi.json) and [media OpenAPI](media-openapi.json).
4. Review [fictional examples](REQUEST_RESPONSE_EXAMPLES.json), [the test PDF](fictional.pdf), [the publication request](fictional_job.json) and [body-map IDs](BODY_MAP_MAPPING.json).
5. Follow the [integration guide](INTEGRATION_GUIDE.md) after explicit authorization. Read [test results](TEST_RESULTS.md) and [known limitations](KNOWN_LIMITATIONS.md) first.

The medical service uses the existing experimental CUDA checkpoint, local OCR and the verified-facts gateway. Deterministic stories use local evidence. The renderer uses the pre-rendered library, existing Azure SSML batching for fictional cases, local Piper fallback and FFmpeg verification. Both engines were tested with their installed environments.

New standalone functionality includes patient statement review, explicit pain-site projection, a revision-bound platform fact and summary view, submitted-frame progress, dynamic described audio and optional media bearer protection. The source classification check requires an explicit boolean. The original fallback fixtures now pass a fictional source flag.

The target service addresses are http://127.0.0.1:8012 and http://127.0.0.1:8014. During the readiness check the already-running media process on 8014 exposed an older API. Start the updated service before integration. Temporary loopback tests on 18112 and 18114 used the new code and were shut down after verification.

The sample PDF and request contain synthetic findings only. Do not reuse simulated decisions for actual reports. The included scripts are test harnesses, with private ports, fresh fictional inputs and isolated checks. Some tests expect prior benchmark fixtures in the adjacent platform docs folder. Keep the test artifacts private.
