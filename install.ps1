[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$configRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$source = Join-Path $PSScriptRoot 'wait-for-command'
$target = Join-Path $configRoot 'skills/wait-for-command'
$files = 'SKILL.md', 'references/shell.md', 'references/wait-conditions.md', 'scripts/load.ps1', 'scripts/bridge.js', 'scripts/run.py', 'scripts/relay.ps1', 'scripts/wait_until.py'

foreach ($file in $files) {
    $from = Join-Path $source $file
    $to = Join-Path $target $file
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($to))
    if (!(Test-Path -LiteralPath $to) -or
        (Get-FileHash -LiteralPath $from).Hash -ne (Get-FileHash -LiteralPath $to).Hash) {
        $staged = "$to.$([guid]::NewGuid()).tmp"
        [IO.File]::Copy($from, $staged)
        [IO.File]::Move($staged, $to, $true)
    }
}

$instructions = Join-Path $configRoot 'AGENTS.md'
$oldRules = @(
    'In Codex Desktop on Windows, use $wait-for-command for noninteractive console work that may take over five seconds, including the total duration of a sequence.'
    'In every local Codex chat on Windows, use $wait-for-command for noninteractive console work that may take over five seconds in total. Finish the turn on its armed receipt and resume from its completion message.'
    'In every local Codex chat on Windows, use $wait-for-command for noninteractive console work that may take over five seconds in total, including process and application status checks. Finish the turn on its armed receipt and resume from its completion message.'
)
$rule = 'In every local Codex chat on Windows, use $wait-for-command for every test run and for noninteractive console work that may take over five seconds in total.'
$existing = if (Test-Path -LiteralPath $instructions) { [IO.File]::ReadAllText($instructions) }
foreach ($oldRule in $oldRules) {
    if ($oldRule -in ($existing -split '\r?\n')) {
        $pattern = '(?m)^' + [regex]::Escape($oldRule) + '(?=\r?$)'
        $existing = [regex]::Replace($existing, $pattern, [Text.RegularExpressions.MatchEvaluator]{ param($match) $rule })
        [IO.File]::WriteAllText($instructions, $existing)
    }
}
if ($rule -notin ($existing -split '\r?\n')) {
    $separator = if ($existing -and !$existing.EndsWith("`n")) { [Environment]::NewLine } else { '' }
    [IO.File]::AppendAllText($instructions, $separator + $rule + [Environment]::NewLine)
}
Write-Output $target, $instructions
