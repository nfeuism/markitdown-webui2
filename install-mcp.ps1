$ErrorActionPreference = 'Stop'
$RuntimeDir = if ($env:MARKITDOWN_APP_DIR) { $env:MARKITDOWN_APP_DIR } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$Python = Join-Path $RuntimeDir '.venv\Scripts\python.exe'
$Server = Join-Path $RuntimeDir 'mcp_server.py'
$Name = 'markitdown-webui2'
if (-not (Test-Path $Python) -or -not (Test-Path $Server)) { throw 'Run install.ps1 first.' }

$Registered = 0
if (Get-Command codex -ErrorAction SilentlyContinue) {
    & codex mcp remove $Name 2>$null | Out-Null
    & codex mcp add --env "MARKITDOWN_APP_DIR=$RuntimeDir" $Name -- $Python $Server
    if ($LASTEXITCODE -eq 0) { Write-Host '✅ Codex MCP registered'; $Registered++ }
}
if (Get-Command claude -ErrorAction SilentlyContinue) {
    & claude mcp remove --scope user $Name 2>$null | Out-Null
    & claude mcp add --scope user --transport stdio --env "MARKITDOWN_APP_DIR=$RuntimeDir" $Name -- $Python $Server
    if ($LASTEXITCODE -eq 0) { Write-Host '✅ Claude Code MCP registered'; $Registered++ }
}
if (Get-Command hermes -ErrorAction SilentlyContinue) {
    "y`n" | & hermes mcp remove $Name 2>$null | Out-Null
    "`n" | & hermes mcp add $Name --command $Python --connect-timeout 120 --env "MARKITDOWN_APP_DIR=$RuntimeDir" --args $Server
    if ($LASTEXITCODE -eq 0) { Write-Host '✅ Hermes Agent MCP registered'; $Registered++ }
}
if ($Registered -eq 0) { Write-Host 'ℹ️  No supported agent CLI found; WebUI installation is complete.' }
