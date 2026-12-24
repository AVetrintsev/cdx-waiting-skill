---
name: wait-for-command
description: Run tests and long Windows console jobs. Hand off idle waits to the same Codex chat and receive results during independent work.
---

# Run a console job

## Test runs

Follow every test run through its terminal result. Wait inline for a quick test. For a local run that may exceed five seconds, choose delivery below. For CI or another managed runner, use its completion notification or [hand off a status check](references/wait-conditions.md). Retain the run ID and report or trace location across turns.

On completion, read the exit status and test report or failure output. Continue the original task in the same chat without a new user request. Diagnose failures, fix causes within the task's scope, and rerun the affected checks with the same completion handling. Finish when the required checks pass or a specific blocker prevents further progress. Report the verified outcome and link the evidence.

## Plan the job

Group steps that can run without an agent decision. Each executable/argument array starts in the job's working directory. For a pipeline, shared shell state or a loop with a terminal condition, use one script. The first nonzero exit stops the sequence.

For process exit, application presence or a status CLI that needs repeated calls, use [waiting for a condition](references/wait-conditions.md). The executor performs the checks and the notifier reports the terminal outcome once.

## Choose delivery for each job

Before launching, identify the next useful step you can take without this result. Checking the job's progress, watching logs for completion and waiting for other jobs all count as waiting.

- **Only waiting remains.** Use `delivery: "queue"` (the default). Also use it when the host lacks `notify()`.
- **Independent work is ready.** Use `delivery: "notify"` only while you can advance the user's task in parallel, such as updating documentation during a test run.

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
    delivery: "queue",
    steps: [
        ["pwsh", "-NoProfile", "-File", "./build.ps1"],
        ["pwsh", "-NoProfile", "-File", "./verify.ps1"],
    ],
});
```

The worker runs with ordinary workspace permissions. Dispatch a step that requires additional access separately, with its task-specific approval question in the `justification` property. The relay requests separate approval for same-chat delivery through the local Codex CLI.

When only shell tools are available, follow [the two shell calls](references/shell.md).

## After launch

If the host yields a cell ID during registration, collect the startup receipt.

**Queue.** On `armed`, report the job ID and **end the turn immediately**. The Windows relay requests resumption of this chat on completion.

**Notify.** Save the `watching` job ID, check `fallback.state` and do the independent work.

- **Independent work ends first.** Report the pending job IDs and **end the turn immediately**. Leave each worker and its existing relay in place. An `armed` fallback makes one queue attempt two minutes after worker exit if receipt is still unconfirmed.
- **Result arrives first.** On `completed`, immediately run the notification's `receive` command in the job's working directory. It reads `result.json` and confirms receipt. For several jobs in the same directory, use `python -I -X utf8 '<installed run.py>' --receive ID1 ID2`. Reading the file directly leaves the fallback pending.

**Delivery problem.** For failed registration, `watch_failed` or `unconfirmed`, check the existing job directory and delivery journal. If the job is pending and automatic delivery is unconfirmed, report that risk with the job ID and trace path when ending the turn.

## Handle the result

A queued progress message beginning with “Задание ещё выполняется” identifies an existing job. If it is still running, acknowledge the update briefly and leave the registered worker and notifier in place. If the message arrived late, use the current manifest and any completion already handled in this chat.

Match the completion message to the job ID and pending user request in this chat. Process each job once, including when a late notification overlaps a queued callback. Read `result.json` and the relevant console output. Continue the original task and link the full `trace.zip` to the user. The archive contains a byte-exact combined stdout/stderr stream and the manifest with arguments, step boundaries, timestamps, exit codes and skipped steps.

For uncertain queue delivery, inspect the receipt's `delivery.json`. A queued message and a resume warning are recorded separately. Actual receipt in the destination chat confirms delivery. Use existing job artifacts for recovery. Replaying a command or requeueing an accepted message can duplicate its effects.
