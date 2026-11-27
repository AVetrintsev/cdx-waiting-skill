$ErrorActionPreference = 'Stop'
$thread = [guid]::Parse($env:CODEX_THREAD_ID)
[pscustomobject]@{
    thread = $thread.ToString()
    runner = Join-Path $PSScriptRoot 'run.py'
    relay = Join-Path $PSScriptRoot 'relay.ps1'
    waitUntil = Join-Path $PSScriptRoot 'wait_until.py'
    bridge = Get-Content -Raw -Encoding utf8 -LiteralPath (Join-Path $PSScriptRoot 'bridge.js')
} | ConvertTo-Json -Compress
