# Platform compatibility

17 of 20 capabilities are supported standalone. Three remain partial. The 20 rows count AI-facing capabilities, including supporting outputs needed for the requested MVP. “Supported” means tested standalone with the required data, before integration. “Partial” identifies a remaining functional gap. The frontend, backend and database were inspected read-only. The platform currently uses fictional facts.

| Platform Feature | Required Input | Expected Output | Existing AI Endpoint | Status | Missing Work |
|---|---|---|---|---|---|
| 1. PDF upload and extraction | PDF, source ID, OCR language | Pages, offsets, warnings, review ID | POST /v1/documents | Supported | Reconcile 15 MB platform limit with 10 MiB AI limit |
| 2. Scanned PDFs and images | Scanned PDF, PNG or JPEG | OCR text and competing readings | POST /v1/documents | Supported | Show OCR warnings and page comparison |
| 3. Written symptoms | Patient text and independent ID | Mentions and separate review | POST /v1/symptoms and /v1/symptom-reviews | Supported | Keep typed notes separate from document text |
| 4. Combined report and patient notes | File and optional symptoms | One combined reviewed story | Two separate reviews | Partial | Single-source publication rejects merged provenance |
| 5. Clinical evidence | Source text | Conditions, symptoms, history, negation, pain attributes | POST /v1/documents or /v1/symptoms | Supported | Display uncertainty and blocked candidates |
| 6. Lab interpretation | Printed result, unit, interval | Exact strings and range comparison | POST /v1/documents, POST review understanding | Supported | Display unavailable comparisons explicitly |
| 7. Dates and follow-up | Source lines and page numbers | Ordered events and supported instructions | POST /v1/timeline, POST /v1/documents | Supported | Dates require review, follow-up vocabulary is limited |
| 8. Body map | Patient-side pain evidence | Exact painLocations list, source anchors, review status | GET review pain-locations, POST /v1/symptoms/pain-locations | Supported | Send only verifiedPainLocations to the protected platform PUT |
| 9. Fact cards | Review ID and revision | MedicalFact array with category, value, source and status | GET review platform | Supported | Preserve evidence fields separately |
| 10. Source review and decisions | Checked pages, revision, fact ID and decision | Updated review and history | POST review source-review and decisions | Supported | Translate approvals, serialize updates, handle 409 |
| 11. Arbitrary fact editing and undo | Free text or status reset | Revised fact | Structured lab correction and source transcription | Partial | Replace unrestricted edits with checked fields and source re-review |
| 12. Summary | Completed reviewed revision | Bilingual summary and accepted facts | GET review platform, POST review understanding | Supported | Platform renders a list and needs narrative display |
| 13. Verified story | Accepted snapshot and checked source | Deterministic plan | POST review publication | Supported | Pin publication to the reviewed revision |
| 14. Video and visual selection | Publication, evidence, source audit, language | Dynamic MP4 and asset attribution | POST /v1/jobs | Supported | Backend must map job to report and revision |
| 15. Language preference | English, Arabic or Both | Requested language tracks | POST /v1/jobs languages | Supported | All three choices tested. Platform still needs a language selector for two outputs |
| 16. Progress and recovery | Opaque job ID | State, phase, frame counts, errors | GET job status and progress | Supported | Add polling and a retry control |
| 17. Player and captions | Ready job, language | MP4, SRT, VTT, range responses | GET job manifest and media | Supported | Populate videoUrl and captionsUrl with protected proxy URLs |
| 18. Audio and transcript | Ready job and language | WAV and readable transcript | GET job media | Supported | Add audio and transcript controls |
| 19. Audio descriptions | Ready job and language | Visually oriented audio-only WAV | GET job described-audio | Supported | Add separate player control |
| 20. Report lifecycle and ownership | User, report, revision, job | Private access, invalidation, deletion | Opaque IDs, optional bearer, revision checks | Partial | Authenticated ownership, retention and deletion across services |

Review shorthand expands to /v1/fact-reviews/{review_id}/{suffix}. Job shorthand expands to /v1/jobs/{job_id}/{suffix}. The platform treats every file in a multi-file upload as its own report. It repeats the same optional symptoms and preferred language. Store these independently for each report.

Sources inspected include frontend/src/App.tsx, types.ts, api.ts, HealthMap.tsx, BodyViewer.tsx, modelView.ts, backend/app/main.py, pain.py, database.py, models, adapters and the integration documents. Local settings, the rotating 3D model, demo sample, report list, uploads and previews are platform responsibilities. The backend stores ReportContext, ReportPain and ReviewFact, but its current summary is a reviewed sample-fact list. The report response has no videoUrl or captionsUrl. The player expects those optional fields. No production bridge has been installed.
