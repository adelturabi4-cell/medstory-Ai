# MedStory AI

MedStory turns a checked report into a bilingual educational story. The browser uses an authenticated FastAPI platform. The platform owns the files, reviews and job links. The medical engine extracts findings and publishes a deterministic story from verified facts. The video engine validates the publication and provides dynamically generated media.

Use fictional inputs for the competition demonstration. The experimental extraction checkpoint and generated explanations require source review and have no clinical validation.

## Local setup

Install Python 3.13, Node 24 and npm. Install the backend requirements with `python -m pip install -r backend/requirements.txt` and run `npm ci` in frontend. Configure backend/.env from backend/.env.example, including a private random media bearer token shared with the video host. Set the path of the fictional sample PDF if it is outside backend/samples. Start the medical and video hosts using their handoff commands, then run `python -m uvicorn app.main:app --port 8000` from backend and `npm run dev` from frontend. Open http://127.0.0.1:5173.

The medical host requires the separate epoch 4 checkpoint, matching tokenizer, OCR data and knowledge files. The video host needs its registry, licensed models, pre-rendered animations, Piper voices, FFmpeg and the medical Python environment for verification. See the engine handoff for exact requirements and licenses. Keep these resources in private local storage.

## Review and playback

Create an account, upload a PDF, PNG or JPEG up to 10 MiB, select the document and story languages separately, and confirm the transcription. Check the evidence for each decision. Review a linked symptom before its location. Only verified sites are mapped. Correct laboratory fields together. Text edits require a new source check. Written observations are separate reports.

Generate the summary, select English, Arabic or Both and start the video. The player supports seeking, volume, speed, fullscreen, captions, transcript, WAV and a separately timed described edition. The backend checks owner, revision and job before serving a media stream. A changed review invalidates earlier stories. A deleted report loses platform access immediately. Engine copies may remain.

## Deployment

Deploy only the frontend to Vercel. Set VITE_API_URL to the HTTPS platform backend origin. Configure exact allowed origins, secure cookies, private service secrets, durable encrypted report and media storage and a persistent backend database. Use a frontend and API on the same site, such as app.example.org and api.example.org, so authenticated media requests can use same-site cookies. The default local proxy uses the same origin. Do not place a service token in the browser.

For temporary hosting use a named Cloudflare Tunnel with Access and a service-token policy for private engine routes. Configure the backend's MEDICAL and MEDIA Access client IDs and secrets separately. Keep the video engine's live callback to the medical service on the trusted host. The browser connects only to the authenticated platform. For permanent deployment use a private network, persistent storage, TLS and a single engine worker per process. The gateway holds in-memory reviews and has a 30-minute inactivity limit. Restarts require renewed review. Do not use serverless functions for inference or rendering.

The standalone handoff reports 312 passing engine tests, 48 mapped region IDs and 17 of 20 supported capabilities. Combined stories, unrestricted edits and downstream deletion are partial. These are engineering results, not clinical accuracy claims.

