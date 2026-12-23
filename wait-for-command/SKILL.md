---
name: wait-for-command
description: Follow tests and long Windows console jobs through completion. Choose a result in the current turn or a queued callback to the same Codex chat. Fix test failures in scope and verify the fix.
---

# Run a console job

## Test runs

Own each test run from launch through its terminal result. Wait inline for a quick test. For a local run that may exceed five seconds, choose delivery below. For CI or another managed runner, use its completion notification or stay on the task until its terminal status is available. Retain the run ID and report or trace location.

On completion, read the exit status and test report or failure output. Continue the original task in the same chat without a new user request. Diagnose failures, fix causes within the task's scope, and rerun the affected checks with the same completion handling. Finish when the required checks pass or a specific blocker prevents further progress. Report the verified outcome and link the evidence.

## Plan the job

Group steps that can run without an agent decision. Each executable/argument array starts in the job's working directory. For a pipeline, shared shell state or a loop with a terminal condition, use one script. The first nonzero exit stops the sequence.

For process exit, application presence or a status CLI that needs repeated calls, use [waiting for a condition](references/wait-conditions.md). The executor performs the checks and the notifier reports the terminal outcome once.

## Choose delivery for each job

Decide at launch without asking the user. Respect any explicit preference.

- Use `delivery: "notify"` when the result could change your next step while you work. Prefer it for overlapping checks and bursts of results. Read each notification promptly to avoid a queued fallback.
- Use `delivery: "queue"` when the result should wait until you finish the current turn, when you can hand off a long wait, or when the host lacks `notify()`. The Windows relay can resume this chat later. Group related steps into one job to limit callbacks. Older calls that omit `delivery` use this mode.

## Launch

In `functions.exec`, load the installed bridge from the skill directory named in the catalog. Use the current call's thread identity. The loader and the runner must belong to the same installed version.

```js
const bootstrap = await tools.exec_command({
    cmd: "& 'C:/path/to/wait-for-command/scripts/load.ps1'",
    max_output_tokens: 5000,
});
if (bootstrap.exit_code !== 0) throw new Error(bootstrap.output);
const runtime = JSON.parse(bootstrap.output);
await Function("return (" + runtime.bridge + ")")()(runtime, {
    workdir: "C:/path/to/project",
    delivery: "notify", // choose "queue" for a later turn
    steps: [
        ["pwsh", "-NoProfile", "-File", "./build.ps1"],
        ["pwsh", "-NoProfile", "-File", "./verify.ps1"],
    ],
});
```

The worker runs with ordinary workspace permissions. Dispatch a step that requires additional access separately, with its task-specific approval question in the `justification` property. The relay requests separate approval for same-chat delivery through the local Codex CLI.

When only shell tools are available, follow [the two shell calls](references/shell.md).

## After launch

**Notify.** Save the `watching` job ID and cell ID. Continue independent work. If you finish first, keep the turn open and use `functions.wait` until the cell finishes. The result arrives via `notify()` even when the wait returns no text.

On `completed`, immediately run the notification's `receive` command in the job's working directory. It reads `result.json` and confirms receipt. You can combine IDs for the same directory in one call to `python -I -X utf8 '<installed run.py>' --receive ID1 ID2`. Reading the file directly leaves the fallback pending.

If `fallback.state` is `armed`, Windows queues one completion when the result remains unconfirmed two minutes after worker exit, even if the turn ended. If registration is unconfirmed, stay with the original worker through completion. For `watch_failed`, `unconfirmed`, or a lost cell, recover from the session, job directory and delivery journal. Handle a late callback for an already processed job only once.

**Queue.** Wait for the `armed` receipt, collecting intermediate cell results if needed. It binds the job to this thread and identifies the trace directory and delivery journal. Finish any independent work, give the job ID and end the turn. If all that remains is waiting, hand off immediately. On registration failure, report the reason and use the existing worker handle or receipt to recover the original job.

## Handle the result

A queued progress message beginning with “Задание ещё выполняется” identifies an existing job. If it is still running, acknowledge the update briefly and leave the registered worker and notifier in place. If the message arrived late, use the current manifest and any completion already handled in this chat.

Match the completion message to the job ID and the pending user request in this chat. Read `result.json` and the relevant console output. Continue the original task and link the full `trace.zip` to the user. The archive contains a byte-exact combined stdout/stderr stream and the manifest with arguments, step boundaries, timestamps, exit codes and skipped steps.

For uncertain queue delivery, inspect the receipt's `delivery.json`. A queued message and a resume warning are recorded separately. Actual receipt in the destination chat confirms delivery. Use existing job artifacts for recovery. Replaying a command or requeueing an accepted message can duplicate its effects.
