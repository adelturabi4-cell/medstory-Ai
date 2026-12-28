param([switch]$NoBrowser, [switch]$AlternatePorts, [int]$PortOffset=0)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$offset=if ($AlternatePorts) {10000} else {$PortOffset}
$run=Join-Path $root $(if ($offset) {".runtime/ports-$offset"} else {'.runtime'})
New-Item -ItemType Directory -Force $run | Out-Null
$envFile=Join-Path $root '.env'
if (Test-Path $envFile) {
  foreach ($line in [IO.File]::ReadAllLines($envFile)) {
    if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)=(.+)$') {
      [Environment]::SetEnvironmentVariable($Matches[1],$Matches[2].Trim(),'Process')
    }
  }
}
$rng=[Security.Cryptography.RandomNumberGenerator]::Create()
foreach ($name in 'MEDSTORY_AI_TOKEN','MEDSTORY_MEDIA_TOKEN') {
  if (![Environment]::GetEnvironmentVariable($name,'Process')) {
    $bytes=[byte[]]::new(48)
    $rng.GetBytes($bytes)
    [Environment]::SetEnvironmentVariable($name,[Convert]::ToBase64String($bytes),'Process')
  }
}
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
$env:PYTHONUTF8='1'
$env:PYTHONNOUSERSITE='1'
$env:MEDSTORY_MEDICAL_ROOT=Join-Path $root 'medical-ai'
$env:MEDSTORY_MEDICAL_PYTHON=Join-Path $root 'medical-ai\.venv\Scripts\python.exe'
$env:MEDSTORY_SAMPLE_PDF=Join-Path $root 'demo\fictional.pdf'
$medicalPort=8012+$offset
$videoPort=8014+$offset
$backendPort=8000+$offset
$frontendPort=5173+$offset
$env:MEDSTORY_MEDICAL_PORT=[string]$medicalPort
$env:MEDSTORY_ORIGINS="http://127.0.0.1:$frontendPort,http://localhost:$frontendPort"
$env:MEDICAL_AI_URL="http://127.0.0.1:$medicalPort" 
$env:MULTIMEDIA_URL="http://127.0.0.1:$videoPort"
$env:MEDSTORY_BACKEND_URL="http://127.0.0.1:$backendPort"
$env:MEDSTORY_AZURE_BATCH='1'
if (!$env:MEDSTORY_TTS_PROVIDER) {$env:MEDSTORY_TTS_PROVIDER='azure'}
foreach ($port in $medicalPort,$videoPort,$backendPort,$frontendPort) {
  $listener=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,$port)
  try { $listener.Start() } catch {
    throw "Port $port is in use. Stop the previous services before starting this copy."
  } finally { $listener.Stop() }
}
function Start-ServiceProcess($name,$folder,$exe,$arguments,$health) {
  $log=Join-Path $run $name
  $process=Start-Process -FilePath $exe -WorkingDirectory (Join-Path $root $folder) -ArgumentList $arguments -WindowStyle Hidden -PassThru -RedirectStandardOutput "$log.log" -RedirectStandardError "$log.err"
  $record=@{id=$process.Id;started=$process.StartTime.ToUniversalTime().Ticks;folder=$folder;name=$name}
  $record | ConvertTo-Json | Set-Content "$log.pid.json" -Encoding UTF8
  for ($attempt=0;$attempt -lt 300;$attempt++) {
    if ($process.HasExited) { throw "$name failed. See $log.err" }
    try {
      $result=Invoke-WebRequest -UseBasicParsing -Uri $health -TimeoutSec 3
      if ($result.StatusCode -eq 200) {
        Write-Host "$name available at $health"
        return
      }
    } catch { Start-Sleep -Milliseconds 500 }
  }
  throw "$name did not become ready. See $log.err"
}
try {
  Start-ServiceProcess 'medical' 'medical-ai' $env:MEDSTORY_MEDICAL_PYTHON @('-B','-m','medstory.experimental') "$env:MEDICAL_AI_URL/health"
  Start-ServiceProcess 'media' 'video-engine' "$root\video-engine\.venv\Scripts\python.exe" @('-B','-m','uvicorn','service:app','--app-dir','src','--host','127.0.0.1','--port', [string]$videoPort,'--workers','1','--no-access-log') "$env:MULTIMEDIA_URL/health"
  Start-ServiceProcess 'backend' 'backend' "$root\backend\.venv\Scripts\python.exe" @('-B','-m','uvicorn','app.main:app','--host','127.0.0.1','--port', [string]$backendPort,'--workers','1','--no-access-log') "$env:MEDSTORY_BACKEND_URL/api/health"
  $env:MEDSTORY_VITE_CACHE=Join-Path $run 'vite-cache'
  Start-ServiceProcess 'frontend' 'frontend' (Get-Command node.exe).Source @('node_modules/vite/bin/vite.js','--host','127.0.0.1','--port', [string]$frontendPort,'--strictPort','--bypass-lock') "http://127.0.0.1:$frontendPort/"
  if (!$NoBrowser) { Start-Process "http://127.0.0.1:$frontendPort/" }
} catch {
  & (Join-Path $root 'stop-all.ps1') -PortOffset $offset
  throw
}

