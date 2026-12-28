# Start the standalone services

Use two PowerShell terminals on the laptop. Check which processes own the configured ports before starting. Existing processes can continue to serve old code until restarted. Keep both services on loopback. Use a single worker in each process because reviews and job coordination are in memory.

Medical service

~~~powershell
Set-Location C:\Users\asus\Desktop\hakathons
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.venv\Scripts\python.exe -B -m medstory.experimental
~~~

Media service

~~~powershell
Set-Location C:\Users\asus\Desktop\hakathons\MedStory-VideoEngine
$env:MEDSTORY_TTS_PROVIDER = 'azure'
$env:MEDSTORY_AZURE_BATCH = '1'
.venv\Scripts\python.exe -B -m uvicorn service:app --app-dir src --host 127.0.0.1 --port 8014 --workers 1 --no-access-log
~~~

Configure MEDSTORY_MEDIA_TOKEN in the media process and backend secret store before any connected use. Send Authorization with Bearer and the token on all job endpoints. Without a configured token, an opaque job ID grants access on the local machine. Keep the secret out of frontend variables and logs. The separate MEDSTORY_AI_TOKEN belongs to the platform pain writer.

The current Azure provider reads AZURE_SPEECH_REGION and AZURE_SPEECH_KEY from process variables or the Windows user environment. Optional MEDSTORY_AZURE_VOICE_EN and MEDSTORY_AZURE_VOICE_AR override the default voices. Set MEDSTORY_TTS_PROVIDER to piper for offline narration. Set MEDSTORY_AZURE_BATCH to 0 to use individual Azure requests. Only fictional submissions may use Azure. Live submissions use local Piper. Never send private patient data to the fictional path.

The medical host uses configs/experimental.json, runs/weak-02/best and local English and Arabic OCR data in assets/tessdata. The video host requires its own virtual environment, the neighboring medical environment for canonical replay, local assets, voices and FFmpeg tools. No new assets or model downloads are needed. The optional local Qwen service on 8013 is outside the deterministic publication path. The general medical app supports MEDSTORY_RUN and MEDSTORY_DEVICE. The experimental host uses its own settings. Leave MEDSTORY_OLLAMA disabled for this workflow.

Check the services

~~~powershell
Invoke-RestMethod http://127.0.0.1:8012/health
Invoke-RestMethod http://127.0.0.1:8014/health
~~~

The experimental health response should report model_status experimental, epoch 4, device cuda and ocr_ready true. Model_ready remains false because this is an experimental checkpoint. The media service reports one worker and en/ar. Check each /openapi.json for the new routes. The loopback readiness test used 18112 and 18114 to avoid occupied ports. The live validation callback uses 8012, so use the configured defaults for a future connected workflow.
