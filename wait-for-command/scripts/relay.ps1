[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('^[a-z0-9]{1,32}-[a-z0-9]{1,32}$')][string]$JobId,
    [switch]$Watch
)

$ErrorActionPreference = 'Stop'
$thread = [guid]::Parse($env:CODEX_THREAD_ID).ToString()
$jobDir = Join-Path (Get-Location).ProviderPath ".scratch/codex-wait/$JobId"
$resultPath = Join-Path $jobDir 'result.json'
$ledger = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) "CodexWait/deliveries/$thread/$JobId"
$deliveryPath = Join-Path $ledger 'delivery.json'
$lastProgressError = $null

function Read-Receipt {
    $share = [IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete
    $stream = [IO.File]::Open($resultPath, 'Open', 'Read', $share)
    try {
        $reader = [IO.StreamReader]::new($stream)
        try { return ($reader.ReadToEnd() | ConvertFrom-Json) } finally { $reader.Dispose() }
    } finally { $stream.Dispose() }
}

function Write-Delivery([string]$State, [string]$Detail = '') {
    $record = [ordered]@{
        job = $JobId; thread = $thread; state = $State; time = [DateTimeOffset]::UtcNow.ToString('o')
        directory = $jobDir; delivery = $deliveryPath; notifierPid = $PID; detail = $Detail
    }
    if ($lastProgressError) { $record.progressError = $lastProgressError }
    $json = $record | ConvertTo-Json -Compress
    [IO.File]::WriteAllText("$deliveryPath.tmp", $json)
    [IO.File]::Move("$deliveryPath.tmp", $deliveryPath, $true)
    return $json
}

function Send-JobMessage([string]$Message) {
    $start = [Diagnostics.ProcessStartInfo]::new($cli)
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.WorkingDirectory = $ledger
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $start.StandardOutputEncoding = $start.StandardErrorEncoding = [Text.Encoding]::UTF8
    foreach ($arg in 'queue','--thread',$thread,'--message',$Message,'--resume') {
        $start.ArgumentList.Add($arg)
    }
    $client = [Diagnostics.Process]::Start($start)
    try {
        $stdout = $client.StandardOutput.ReadToEndAsync()
        $stderr = $client.StandardError.ReadToEndAsync()
        if (!$client.WaitForExit(60000)) {
            $client.Kill()
            throw 'Codex queue timed out. Acceptance is unknown.'
        }
        $reply = ($stdout.GetAwaiter().GetResult() + "`n" + $stderr.GetAwaiter().GetResult()).Trim()
        if ($client.ExitCode -ne 0) { throw "codex queue exit $($client.ExitCode). $reply" }
        $state = if ($reply -match '(?im)^warning:.*resume') { 'queued_with_warning' } else { 'queued' }
        return [pscustomobject]@{ state = $state; detail = $reply }
    } finally { $client.Dispose() }
}

function Send-RunningNotice {
    $notice = [ordered]@{ job = $JobId; thread = $thread; time = [DateTimeOffset]::UtcNow.ToString('o') }
    try {
        $reply = Send-JobMessage "Задание ещё выполняется. wait-for-command $JobId. Итог придёт в этот чат."
        $notice.state = $reply.state
        $notice.detail = $reply.detail
    } catch {
        $notice.state = 'failed'
        $notice.detail = $_.Exception.Message
    }
    $line = ($notice | ConvertTo-Json -Compress) + [Environment]::NewLine
    [IO.File]::AppendAllText((Join-Path $ledger 'progress.jsonl'), $line)
}

if (!$Watch) {
    # The child owns the process handle and the queue call after this launcher exits.
    $launch = [Diagnostics.ProcessStartInfo]::new([Environment]::ProcessPath)
    $launch.UseShellExecute = $false
    $launch.CreateNoWindow = $true
    $launch.WorkingDirectory = (Get-Location).ProviderPath
    $launch.RedirectStandardOutput = $true
    $launch.RedirectStandardError = $true
    foreach ($argument in '-NoProfile','-NonInteractive','-File',$PSCommandPath,'-JobId',$JobId,'-Watch') {
        $launch.ArgumentList.Add($argument)
    }
    $child = [Diagnostics.Process]::Start($launch)
    try {
        $line = $child.StandardOutput.ReadLineAsync().GetAwaiter().GetResult()
        if (!$line) { throw "Relay startup failed. $($child.StandardError.ReadToEnd())" }
        $ready = $line | ConvertFrom-Json
        if ($ready.state -ne 'armed') { throw "Relay startup failed. $($ready.detail)" }
        Write-Output $line
    } finally { $child.Dispose() }
    return
}

$cli = $env:CODEX_APP_RUNTIME_CLI_PATH
if (!$cli) { $cli = Join-Path $env:LOCALAPPDATA 'Programs/OpenAI/Codex/bin/codex.exe' }
if (![IO.File]::Exists($cli)) { throw 'Codex CLI executable unavailable' }
[void][IO.Directory]::CreateDirectory($ledger)
# An exclusive registration prevents two notifications if the caller repeats the handoff.
[IO.File]::Open((Join-Path $ledger 'registration'), 'CreateNew', 'Write', 'None').Dispose()
$announced = $false
try {
    # Only registration races startup. From the receipt onwards Windows signals process exit.
    $startup = [Diagnostics.Stopwatch]::StartNew()
    while (![IO.File]::Exists($resultPath)) {
        if ($startup.Elapsed.TotalSeconds -ge 60) { throw 'Runner did not publish its receipt' }
        Start-Sleep -Milliseconds 100
    }
    $result = Read-Receipt
    if ($result.thread -ne $thread -or $result.job -ne $JobId) { throw 'Receipt identity mismatch' }
    $worker = $null
    if ($result.state -eq 'running' -or ![IO.File]::Exists((Join-Path $jobDir 'trace.zip'))) {
        try { $worker = [Diagnostics.Process]::GetProcessById([int]$result.pid) }
        catch [ArgumentException] { } # The worker can exit between publishing and registration.
        if ($worker) {
            try {
                [void]$worker.Handle
                $started = ([DateTimeOffset]$result.started).UtcDateTime
                if ($worker.StartTime.ToUniversalTime() -gt $started.AddMilliseconds(1)) {
                    $worker.Dispose()
                    $worker = $null
                }
            } catch [InvalidOperationException] { $worker = $null }
        }
    }
    [Console]::WriteLine((Write-Delivery 'armed'))
    [Console]::Out.Flush()
    $announced = $true
    if ($worker) {
        try {
            $intervalMs = [int][TimeSpan]::FromMinutes(135).TotalMilliseconds
            while (!$worker.WaitForExit($intervalMs)) {
                try {
                    if ((Read-Receipt).state -eq 'running' -and !$worker.HasExited) { Send-RunningNotice }
                } catch {
                    # Preserve the completion watch across a transient receipt or journal failure.
                    $lastProgressError = $_.Exception.Message
                }
            }
        } finally { $worker.Dispose() }
    }

    $result = Read-Receipt
    $zip = Join-Path $jobDir 'trace.zip'
    $state = if ($result.state -in 'succeeded','failed' -and [IO.File]::Exists($zip)) {
        "Код выхода $([int64]$result.exit_code). Полный трейс: $zip"
    } else { 'Исполнитель прервался. Доступны сохранённые данные.' }
    $message = "Задание wait-for-command $JobId завершилось. $state`nКоманды и время: $resultPath`nВывод: $(Join-Path $jobDir 'console.log')"
    $null = Write-Delivery 'sending'
    $reply = Send-JobMessage $message
    $null = Write-Delivery $reply.state $reply.detail
} catch {
    $failure = Write-Delivery 'failed' $_.Exception.Message
    if (!$announced) { [Console]::WriteLine($failure) }
    exit 1
}
