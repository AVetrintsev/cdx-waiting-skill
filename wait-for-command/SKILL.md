---
name: wait-for-command
description: Dispatch long or uncertain Windows console work, including sequences over five seconds and waiting for a process, app state or deadline. Finish the turn after handoff. A Windows notifier queues the full trace for the originating Codex chat and requests its resumption.
---

# Hand off a console job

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

The worker runs with ordinary workspace permissions. Dispatch a step that requires additional access separately, with its task-specific approval question in the `justification` property. The separate approval for the installed notifier allows it to post the completion to the same chat through the local Codex CLI.

When only shell tools are available, follow [the two shell calls](references/shell.md).

## End the turn

An `armed` receipt binds the job to the originating thread and identifies its trace directory and delivery journal. If the shell host yields an intermediate cell ID, collect the registration result until you see this receipt. Once armed, give the job ID and **finish the turn immediately**. Windows owns the remaining wait. On registration failure, report the reason and use the existing worker handle or receipt to recover the original job.

## Resume

Match the completion message to the job ID and the pending user request in this chat. Read `result.json` and the relevant console output. Continue the original task and link the full `trace.zip` to the user. The archive contains a byte-exact combined stdout/stderr stream and the manifest with arguments, step boundaries, timestamps, exit codes and skipped steps.

If delivery is in doubt, inspect the receipt's `delivery.json`. A queued message and a resume warning are recorded separately. Actual receipt in the destination chat confirms delivery. Use existing job artifacts for recovery; replaying a command or requeueing an accepted message can duplicate its effects.
