param([switch]$VerifyOnly)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
function RequireFile($path) {
  $item=Get-Item -LiteralPath (Join-Path $root $path) -ErrorAction SilentlyContinue
  if (!$item -or $item.Length -eq 0) {throw "Missing asset: $path. See docs/INSTALL.md."}
}
$resources=@('models/weak-02/best/tagger.safetensors','models/weak-02/best/tokenizer.json',
'models/qwen/qwen2.5-3b-instruct-q4_k_m.gguf','medical-ai/assets/encoder/model.safetensors',
'medical-ai/assets/tessdata/eng.traineddata','medical-ai/assets/tessdata/ara.traineddata',
'video-engine/voices/en.onnx','video-engine/voices/ar.onnx','video-engine/tools/ffprobe.exe',
'video-engine/assets/medical_asset_registry.json','video-engine/assets/medical_asset_groups.json',
'video-engine/assets/medical_visual_knowledge.json','video-engine/assets/asset_render_cache/education/body.png',
'video-engine/preview/body.png','video-engine/frames/glucose/f0001.png','video-engine/frames/heart/f0001.png',
'demo/fictional.pdf')
foreach ($asset in $resources) {RequireFile $asset}
foreach ($target in 'heart','brain','pancreas','kidneys') {
  foreach ($view in 'front','alternate') {RequireFile "video-engine/assets/asset_render_cache/library-v4/$target-$view.png"}
  RequireFile "video-engine/assets/asset_render_cache/library-v4/body-$target.png"
}
foreach ($process in 'cellular','filtration','cerebral','coronary') {
  foreach ($variant in 0,1) {RequireFile "video-engine/assets/asset_render_cache/library-v4/$process-$variant.zip"}
}
$cfg=Get-Content -Raw "$root/medical-ai/configs/experimental.json" | ConvertFrom-Json
if ((Get-FileHash "$root/models/weak-02/best/tagger.safetensors" -Algorithm SHA256).Hash -ne $cfg.sha256) {
  throw 'Checkpoint checksum mismatch'
}
foreach ($name in 'medical-ai','video-engine','backend') {
  $folder=Join-Path $root $name
  $exe=Join-Path $folder '.venv/Scripts/python.exe'
  $req=if ($name -eq 'video-engine') {'requirements-video.txt'} else {'requirements.txt'}
  if (!(Test-Path $exe) -and !$VerifyOnly) {
    & python -m venv "$folder/.venv"
    if ($LASTEXITCODE -ne 0) {throw "Could not create $name environment"}
    & $exe -m pip install -r "$folder/$req"
    if ($LASTEXITCODE -ne 0) {throw "Dependency installation failed for $name"}
  }
  if (!(Test-Path $exe)) {throw "Missing Python environment for $name"}
  Push-Location $folder
  try {
    & $exe -B "$root/scripts/check-dependencies.py" $name
    if ($LASTEXITCODE -ne 0) {throw "Dependency check failed for $name"}
  } finally {Pop-Location}
}
if (!(Test-Path "$root/frontend/node_modules/vite/bin/vite.js") -and !$VerifyOnly) {
  & npm.cmd ci --prefix "$root/frontend"
  if ($LASTEXITCODE -ne 0) {throw 'Frontend dependency installation failed'}
}
RequireFile 'frontend/node_modules/vite/bin/vite.js'
Write-Host 'Local assets and dependencies verified.'

