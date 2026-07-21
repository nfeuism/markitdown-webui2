$RuntimeDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidFile = Join-Path $RuntimeDir 'webui.pid'
$Python = Join-Path $RuntimeDir '.venv\Scripts\python.exe'
$Server = Join-Path $RuntimeDir 'serve.py'
if (Test-Path $PidFile) {
    $WebPid = Get-Content $PidFile -ErrorAction SilentlyContinue
    if ($WebPid) {
        $Candidate = Get-CimInstance Win32_Process -Filter "ProcessId = $WebPid" -ErrorAction SilentlyContinue
        if ($Candidate -and $Candidate.ExecutablePath -eq $Python -and $Candidate.CommandLine -and $Candidate.CommandLine.Contains($Server)) {
            Stop-Process -Id $WebPid -Force -ErrorAction SilentlyContinue
        }
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}
Write-Host 'Stopped MarkItDown WebUI 2.'
