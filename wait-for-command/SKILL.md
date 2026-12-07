---
name: wait-for-command
description: Follow every test run through its result, fix failures in scope, and verify the fix. Hand off long or uncertain Windows console work and resume the originating Codex chat on completion.
---

# Hand off a console job

## Test runs

Own each test run from launch through its terminal result. Wait inline for a quick test. For a local run that may exceed five seconds, use the handoff below and get an `armed` receipt before ending the turn. For CI or another managed runner, use its completion notification or stay on the task until its terminal status is available. Retain the run ID and report or trace location.

On completion, read the exit status and test report or failure output. Continue the original task in the same chat without a new user request. Diagnose failures, fix causes within the task's scope, and rerun the affected checks with the same completion handling. Finish when the required checks pass or a specific blocker prevents further progress. Report the verified outcome and link the evidence.

## Plan the job

Group steps that can run without an agent decision. Each executable/argument array starts in the job's working directory. For a pipeline, shared shell state or a loop with a terminal condition, use one script. The first nonzero exit stops the sequence.

For process exit, application presence or a status CLI that needs repeated calls, use [waiting for a condition](references/wait-conditions.md). The executor performs the checks and the notifier reports the terminal outcome once.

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
    steps: [
        ["pwsh", "-NoProfile", "-File", "./build.ps1"],
        ["pwsh", "-NoProfile", "-File", "./verify.ps1"],
    ],
});
```

The worker runs with ordinary workspace permissions. Dispatch a step that requires additional access separately, with its task-specific approval question in the `justification` property. The separate approval for the installed notifier allows it to send progress and completion messages to the same chat through the local Codex CLI.

When only shell tools are available, follow [the two shell calls](references/shell.md).

## End the turn

An `armed` receipt binds the job to the originating thread and identifies its trace directory and delivery journal. If the shell host yields an intermediate cell ID, collect the registration result until you see this receipt. Once armed, give the job ID and **finish the turn immediately**. Windows owns the remaining wait. On registration failure, report the reason and use the existing worker handle or receipt to recover the original job.

## Resume

A progress message beginning with “Задание ещё выполняется” identifies an existing job. If it is still running, acknowledge the update briefly and leave the registered worker and notifier in place. If the message arrived late, use the current manifest and any completion already handled in this chat.

Match the completion message to the job ID and the pending user request in this chat. Read `result.json` and the relevant console output. Continue the original task and link the full `trace.zip` to the user. The archive contains a byte-exact combined stdout/stderr stream and the manifest with arguments, step boundaries, timestamps, exit codes and skipped steps.

If delivery is in doubt, inspect the receipt's `delivery.json`. A queued message and a resume warning are recorded separately. Actual receipt in the destination chat confirms delivery. Use existing job artifacts for recovery; replaying a command or requeueing an accepted message can duplicate its effects.
