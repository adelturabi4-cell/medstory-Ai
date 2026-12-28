param([int]$PortOffset=0)
$ErrorActionPreference='Stop'
$run=Join-Path $PSScriptRoot $(if ($PortOffset) {".runtime/ports-$PortOffset"} else {'.runtime'})
foreach ($name in 'frontend','backend','media','medical') {
  $file=Join-Path $run "$name.pid.json"
  if (!(Test-Path $file)) {continue}
  $record=Get-Content -Raw $file | ConvertFrom-Json
  $process=Get-Process -Id $record.id -ErrorAction SilentlyContinue
  if ($process -and $process.StartTime.ToUniversalTime().Ticks -eq [long]$record.started) {
    $children=Get-CimInstance Win32_Process -Filter "ParentProcessId=$($record.id)" -ErrorAction SilentlyContinue
    foreach ($child in $children) {
      if ($child.Name -eq 'python.exe' -and $child.CommandLine -match 'medstory.experimental|service:app|app.main:app') {
        Stop-Process -Id $child.ProcessId -ErrorAction SilentlyContinue
      }
    }
    Stop-Process -Id $record.id -ErrorAction SilentlyContinue
    Write-Host "Stopped $name"
  }
  Remove-Item -LiteralPath $file
}

