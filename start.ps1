$ErrorActionPreference = 'Stop'
$RuntimeDir = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $RuntimeDir 'runtime-env.ps1')
$PidFile = Join-Path $RuntimeDir 'webui.pid'
$Python = Join-Path $RuntimeDir '.venv\Scripts\python.exe'
$Server = Join-Path $RuntimeDir 'serve.py'

function Get-OwnedWebProcess([int]$ProcessId) {
    $Candidate = Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction SilentlyContinue
    if ($Candidate -and $Candidate.ExecutablePath -eq $Python -and $Candidate.CommandLine -and $Candidate.CommandLine.Contains($Server)) { return $Candidate }
    return $null
}

if (Test-Path $PidFile) {
    $OldPid = Get-Content $PidFile -ErrorAction SilentlyContinue
    if ($OldPid -and (Get-OwnedWebProcess ([int]$OldPid))) { Write-Host "Already running: http://localhost:$env:PORT"; exit 0 }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}
$ServerArgument = ('"{0}"' -f $Server)
$Process = Start-Process -FilePath $Python -ArgumentList $ServerArgument -WorkingDirectory $RuntimeDir -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $RuntimeDir 'logs\webui.out.log') -RedirectStandardError (Join-Path $RuntimeDir 'logs\webui.err.log')
$Process.Id | Set-Content -Encoding ASCII -Path $PidFile
Write-Host "Started: http://localhost:$env:PORT"
