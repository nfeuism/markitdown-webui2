$RuntimeDir = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $RuntimeDir 'runtime-env.ps1')
$PidFile = Join-Path $RuntimeDir 'webui.pid'
$Running = $false
if (Test-Path $PidFile) {
    $WebPid = Get-Content $PidFile -ErrorAction SilentlyContinue
    $Running = [bool]($WebPid -and (Get-Process -Id $WebPid -ErrorAction SilentlyContinue))
}
Write-Host "Process: $(if ($Running) { 'running' } else { 'stopped' })"
try { Invoke-RestMethod -Uri "http://localhost:$env:PORT/health" -TimeoutSec 3 | ConvertTo-Json -Depth 5 } catch { Write-Host 'HTTP health: unavailable' }
