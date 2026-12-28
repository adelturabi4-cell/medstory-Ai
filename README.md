# MedStory AI

MedStory turns a report into a bilingual educational story. The browser opens a private guest session automatically; no sign-in is required. The FastAPI platform owns each guest's files, reviews and job links. The medical engine extracts findings and publishes a deterministic story from verified facts. The video engine validates the publication and provides dynamically generated media.

Use fictional inputs for the competition demonstration. The experimental extraction checkpoint and generated explanations require source review and have no clinical validation.

## Local setup

Install Python 3.13, Node 24 and npm. Provision the private resources listed in setup.ps1. Run `./setup.ps1` and `./start-all.ps1` from this directory in PowerShell. Open http://127.0.0.1:5173. Use `-PortOffset 21000` for port 26173 if the defaults are occupied. Use the same offset when stopping the services. The launcher generates private service credentials for the session. Run `./scripts/test-all.ps1` with the local fixtures installed.

The medical host requires the separate epoch 4 checkpoint, matching tokenizer, OCR data and knowledge files. The video host needs its registry, licensed models, pre-rendered animations, Piper voices, FFmpeg and the medical Python environment for verification. See the engine handoff for exact requirements and licenses. Keep these resources in private local storage.

## Review and playback

A private guest session opens automatically. Upload a PDF, PNG or JPEG up to 10 MiB, enter written symptoms or try the fictional sample. Choose the video language and confirm consent. A single submission starts analysis and video generation when sufficient verified findings remain. The summary shows automatic decisions and exclusions. Use Review and correct to revise a transcription or a laboratory result. Scans and doubtful text require a source check. Written observations are separate reports.

Choose English, Arabic or Both for narration. The player supports seeking, volume, speed, fullscreen, captions, transcript, WAV and a separately timed described edition. The backend checks owner, revision and job before serving a media stream. A changed review invalidates earlier stories. A deleted report loses platform access immediately. Engine copies may remain.

## Public demo licensing

Keep Piper weights, generated audio, model checkpoints and private source files outside Git and the public build. Arabic Piper redistribution rights remain unresolved. The local demo uses private Piper narration and audio descriptions. Do not publish these tracks or expose the local media service. Preserve the anatomy credits in the player and the asset license manifest. Respect share-alike restrictions for adapted assets.

[Microsoft Azure Product Terms](https://www.microsoft.com/licensing/terms/product/MicrosoftAzure/all) permit paid-tier prebuilt neural TTS output. Confirm the paid tier and rights to the fictional text before using Azure Arabic narration. The current live route uses local Piper. A public demo requires an approved fictional-only Azure path and a fail-closed policy for both narration and descriptions if Azure is unavailable. Keep private reports out of cloud synthesis.

## Deployment

Deploy only the frontend to Vercel. Set VITE_API_URL to the HTTPS platform backend origin. Configure exact allowed origins, secure cookies, private service secrets, durable encrypted report and media storage and a persistent backend database. Use a frontend and API on the same site, such as app.example.org and api.example.org, so authenticated media requests can use same-site cookies. The default local proxy uses the same origin. Do not place a service token in the browser.

For temporary hosting use a named Cloudflare Tunnel with Access and a service-token policy for private engine routes. Configure the backend's MEDICAL and MEDIA Access client IDs and secrets separately. Keep the video engine's live callback to the medical service on the trusted host. The browser connects only to the authenticated platform. For permanent deployment use a private network, persistent storage, TLS and a single engine worker per process. The gateway holds in-memory reviews and has a 30-minute inactivity limit. Restarts require renewed review. Do not use serverless functions for inference or rendering.

The historical standalone handoff reports 312 passing engine tests, 48 mapped region IDs and 17 of 20 supported capabilities. Combined stories, unrestricted edits and downstream deletion are partial. These are engineering results, not clinical accuracy claims.
