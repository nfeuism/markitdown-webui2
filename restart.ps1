$RuntimeDir = Split-Path -Parent $MyInvocation.MyCommand.Path
& (Join-Path $RuntimeDir 'stop.ps1')
& (Join-Path $RuntimeDir 'start.ps1')
