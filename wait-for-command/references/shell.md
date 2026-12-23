# Shell-only clients on Windows

Shell-only clients lack the bridge's in-turn `notify()`. Use the queue handoff below. Use the installed skill's absolute script paths and the same absolute working directory in both calls. Codex supplies `CODEX_THREAD_ID`.

1. Run the plan in the ordinary shell tool with its shortest supported initial yield. Use this standard-input format. The first output line gives the generated job ID, thread, PID and directory.

   ```powershell
   $OutputEncoding = [Text.UTF8Encoding]::new($false)
   @'
   [["pwsh","-NoProfile","-File","./build.ps1"],["pwsh","-NoProfile","-File","./verify.ps1"]]
   '@ | python -I 'C:/path/to/wait-for-command/scripts/run.py'
   exit $LASTEXITCODE
   ```

   A shell tool can return a live session handle. If the initial response contains only that handle, collect the first receipt from it. If the runner exits before the initial yield, consume its completed trace directly.

2. For a running job, launch the notifier with the receipt's job ID and the shell tool's scoped approval to access the local Codex queue. Wait only for its startup receipt.

   ```powershell
   pwsh -NoProfile -File 'C:/path/to/wait-for-command/scripts/relay.ps1' -JobId 'ID-FROM-RECEIPT'
   ```

Follow **Queue** under [After launch](../SKILL.md#after-launch) when the notifier reports `armed`.
