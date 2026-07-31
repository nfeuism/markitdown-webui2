$ErrorActionPreference = 'Stop'

if ($env:OS -ne 'Windows_NT') {
    throw 'install.ps1 supports Windows only. Run ./install.sh on macOS.'
}

$SourceDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RuntimeDir = if ($env:MARKITDOWN_APP_DIR) { $env:MARKITDOWN_APP_DIR } else { Join-Path $env:LOCALAPPDATA 'MarkItDownWebUI2\runtime' }
$Port = if ($env:PORT) { $env:PORT } else { '5001' }
$MaxFileSize = if ($env:MAX_FILE_SIZE_MB) { $env:MAX_FILE_SIZE_MB } else { '500' }
$MaxBatchFiles = if ($env:MAX_BATCH_FILES) { $env:MAX_BATCH_FILES } else { '20' }
$MaxBatchTotal = if ($env:MAX_BATCH_TOTAL_MB) { $env:MAX_BATCH_TOTAL_MB } else { '2000' }
$CleanupAge = if ($env:CLEANUP_AGE_HOURS) { $env:CLEANUP_AGE_HOURS } else { '1' }
$HistoryRetention = if ($env:HISTORY_RETENTION_DAYS) { $env:HISTORY_RETENTION_DAYS } else { '30' }
$InstallMcp = if ($env:INSTALL_MCP) { $env:INSTALL_MCP } else { '1' }
$InstallLocalOcr = if ($env:INSTALL_LOCAL_OCR) { $env:INSTALL_LOCAL_OCR } else { '1' }
$Uv = (Get-Command uv -ErrorAction SilentlyContinue).Source

if (-not $Uv) {
    Write-Host '==> Installing uv Python manager ...'
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    foreach ($Candidate in @((Join-Path $env:USERPROFILE '.local\bin\uv.exe'), (Join-Path $env:USERPROFILE '.cargo\bin\uv.exe'))) {
        if (Test-Path $Candidate) { $Uv = $Candidate; break }
    }
}
if (-not $Uv) { throw 'uv installation finished, but uv.exe was not found.' }

Write-Host '==> Installing MarkItDown WebUI 2'
Write-Host "    Runtime: $RuntimeDir"
Write-Host "    WebUI:   http://localhost:$Port"
New-Item -ItemType Directory -Force -Path $RuntimeDir, (Join-Path $RuntimeDir 'logs'), (Join-Path $RuntimeDir 'uploads') | Out-Null

$Excluded = @('.git', '.venv', 'logs', 'uploads', '__pycache__')
if ([IO.Path]::GetFullPath($SourceDir) -ne [IO.Path]::GetFullPath($RuntimeDir)) {
    & robocopy.exe $SourceDir $RuntimeDir /MIR /R:2 /W:1 /XD $Excluded /XF runtime-env.ps1 webui.pid /NFL /NDL /NJH /NJS /NP | Out-Null
    $RoboCode = $LASTEXITCODE
    if ($RoboCode -ge 8) { throw "Could not copy application files (robocopy exit $RoboCode)." }
}

$Python = Join-Path $RuntimeDir '.venv\Scripts\python.exe'
if (-not (Test-Path $Python)) {
    Write-Host '==> Creating isolated Python 3.12 environment ...'
    & $Uv venv --python 3.12 (Join-Path $RuntimeDir '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
}

Write-Host '==> Installing WebUI and MCP dependencies ...'
& $Uv pip install --python $Python -q -r (Join-Path $RuntimeDir 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'WebUI dependency installation failed.' }

$OcrBackend = 'none'
if ($InstallLocalOcr -eq '1') {
    & $Uv pip install --python $Python -q -r (Join-Path $RuntimeDir 'requirements-windows-ocr.txt')
    if ($LASTEXITCODE -ne 0) { throw 'RapidOCR installation failed.' }

    $HasNvidia = [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
    if ($HasNvidia) {
        Write-Host '==> NVIDIA GPU found; installing ONNX Runtime CUDA ...'
        & $Uv pip uninstall --python $Python onnxruntime onnxruntime-gpu 2>$null | Out-Null
        & $Uv pip install --python $Python -q 'onnxruntime-gpu[cuda,cudnn]>=1.21,<2'
        if ($LASTEXITCODE -eq 0) {
            Push-Location $RuntimeDir
            try {
                $CudaCheck = & $Python -c "from local_ocr import _load_rapidocr; _load_rapidocr(True); print('cuda-ok')"
                if ($LASTEXITCODE -eq 0 -and $CudaCheck -match 'cuda-ok') { $OcrBackend = 'nvidia-cuda' }
            } finally { Pop-Location }
        }
    }
    if ($OcrBackend -ne 'nvidia-cuda') {
        Write-Host '==> Installing RapidOCR CPU fallback ...'
        & $Uv pip uninstall --python $Python onnxruntime-gpu 2>$null | Out-Null
        & $Uv pip install --python $Python -q 'onnxruntime>=1.21,<2'
        if ($LASTEXITCODE -ne 0) { throw 'ONNX Runtime CPU installation failed.' }
        $OcrBackend = 'cpu'
    }
}

$EnvFile = Join-Path $RuntimeDir 'runtime-env.ps1'
@"
`$env:PORT = '$Port'
`$env:MAX_FILE_SIZE_MB = '$MaxFileSize'
`$env:MAX_BATCH_FILES = '$MaxBatchFiles'
`$env:MAX_BATCH_TOTAL_MB = '$MaxBatchTotal'
`$env:CLEANUP_AGE_HOURS = '$CleanupAge'
`$env:HISTORY_RETENTION_DAYS = '$HistoryRetention'
`$env:MARKITDOWN_APP_DIR = '$($RuntimeDir.Replace("'", "''"))'
`$env:MARKITDOWN_UPLOAD_DIR = '$((Join-Path $RuntimeDir 'uploads').Replace("'", "''"))'
`$env:MARKITDOWN_DATA_DIR = '$((Join-Path $RuntimeDir 'uploads\\data').Replace("'", "''"))'
`$env:MARKITDOWN_BATCH_DIR = '$((Join-Path $RuntimeDir 'uploads\\batches').Replace("'", "''"))'
"@ | Set-Content -Encoding UTF8 -Path $EnvFile

$StartupDir = [Environment]::GetFolderPath('Startup')
$StartupCmd = Join-Path $StartupDir 'MarkItDownWebUI2.cmd'
@"
@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "$RuntimeDir\start.ps1"
"@ | Set-Content -Encoding Default -Path $StartupCmd

if ($InstallMcp -eq '1') {
    Write-Host '==> Registering installed agent clients ...'
    & (Join-Path $RuntimeDir 'install-mcp.ps1')
}

& (Join-Path $RuntimeDir 'restart.ps1')
$Ready = $false
for ($Attempt = 0; $Attempt -lt 120; $Attempt++) {
    try {
        Invoke-RestMethod -Uri "http://localhost:$Port/health" -TimeoutSec 2 | Out-Null
        $Ready = $true
        break
    } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $Ready) { throw "Installation finished, but WebUI is unhealthy. Check $RuntimeDir\logs\webui.err.log" }
Write-Host "✅ Ready: http://localhost:$Port"
Write-Host "   OCR backend: $OcrBackend (Auto always falls back to CPU when needed)"
