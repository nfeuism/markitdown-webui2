$RuntimeDir = Split-Path -Parent $MyInvocation.MyCommand.Path
& (Join-Path $RuntimeDir 'stop.ps1')
Remove-Item (Join-Path ([Environment]::GetFolderPath('Startup')) 'MarkItDownWebUI2.cmd') -Force -ErrorAction SilentlyContinue
$Name = 'markitdown-webui2'
if (Get-Command codex -ErrorAction SilentlyContinue) { & codex mcp remove $Name 2>$null | Out-Null }
if (Get-Command claude -ErrorAction SilentlyContinue) { & claude mcp remove --scope user $Name 2>$null | Out-Null }
if (Get-Command hermes -ErrorAction SilentlyContinue) { "y`n" | & hermes mcp remove $Name 2>$null | Out-Null }
Write-Host 'Removed startup and MCP registrations. Runtime files and OCR models were kept.'
