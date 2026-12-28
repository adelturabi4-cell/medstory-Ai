$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$logs=Join-Path $root '.runtime/tests'
New-Item -ItemType Directory -Force $logs | Out-Null
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
$env:PYTHONUTF8='1'
$env:PYTHONNOUSERSITE='1'
$env:MEDSTORY_MEDICAL_ROOT="$root/medical-ai"
$env:MEDSTORY_MEDICAL_PYTHON="$root/medical-ai/.venv/Scripts/python.exe"
$env:MEDSTORY_MEDIA_TOKEN=''
$env:MEDSTORY_AI_TOKEN=''
$env:MEDSTORY_TTS_PROVIDER='piper'
$env:PYTHONDONTWRITEBYTECODE='1'
foreach ($folder in 'medical-ai','video-engine','backend') {
  Push-Location "$root/$folder"
  try {
    $args=@('-B','-m','pytest','tests','-q','--tb=short',"--basetemp=$logs/$folder-$([guid]::NewGuid().ToString('N'))",'-p','no:cacheprovider')
    & './.venv/Scripts/python.exe' @args
    if ($LASTEXITCODE -ne 0) {throw "Tests failed for $folder"}
  } finally {Pop-Location}
}
& npm.cmd test --prefix "$root/frontend"
if ($LASTEXITCODE -ne 0) {throw 'Frontend tests failed'}
& npm.cmd run build --prefix "$root/frontend"
if ($LASTEXITCODE -ne 0) {throw 'Production build failed'}

