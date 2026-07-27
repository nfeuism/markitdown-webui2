$ErrorActionPreference = 'Stop'

if ($env:OS -ne 'Windows_NT') {
    throw 'This installer is for Windows. Use scripts/bootstrap.sh on macOS.'
}

$Repo = if ($env:MARKITDOWN_REPO_ZIP) { $env:MARKITDOWN_REPO_ZIP } else { 'https://github.com/nfeuism/markitdown-webui2/archive/refs/heads/main.zip' }
$ManagedSource = -not [bool]$env:MARKITDOWN_SOURCE_DIR
$Source = if ($env:MARKITDOWN_SOURCE_DIR) { $env:MARKITDOWN_SOURCE_DIR } else { Join-Path $env:LOCALAPPDATA 'MarkItDownWebUI2\source' }
$TempRoot = Join-Path ([IO.Path]::GetTempPath()) ("markitdown-webui2-" + [guid]::NewGuid().ToString('N'))
$Zip = Join-Path $TempRoot 'source.zip'

Write-Host '==> Downloading MarkItDown WebUI 2 ...'
New-Item -ItemType Directory -Force -Path $TempRoot | Out-Null
try {
    Invoke-WebRequest -UseBasicParsing -Uri $Repo -OutFile $Zip
    Expand-Archive -Path $Zip -DestinationPath $TempRoot -Force
    $Expanded = Get-ChildItem -Path $TempRoot -Directory | Where-Object { $_.Name -like 'markitdown-webui2-*' } | Select-Object -First 1
    if (-not $Expanded) { throw 'The downloaded repository archive is invalid.' }
    New-Item -ItemType Directory -Force -Path $Source | Out-Null
    $CopyMode = if ($ManagedSource) { '/MIR' } else { '/E' }
    & robocopy.exe $Expanded.FullName $Source $CopyMode /R:2 /W:1 /XD .git /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Could not update the source cache (robocopy exit $LASTEXITCODE)." }
    & (Join-Path $Source 'install.ps1')
} finally {
    Remove-Item -Path $TempRoot -Recurse -Force -ErrorAction SilentlyContinue
}
