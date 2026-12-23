# wait-for-command

A Windows skill for local Codex chats. Codex can receive a console result while it works or hand off a long wait and resume in the same chat later. The job can run a single command, a sequence, or repeated status checks until an application is ready, fails, or reaches a deadline.

## Install with npx

Run in PowerShell. You need Windows, a local Codex installation with `codex queue --help`, PowerShell 7 (`pwsh`), Python 3 (`python`), and Node.js with `npx`.

```powershell
npx skills add AVetrintsev/cdx-waiting-skill --skill wait-for-command --agent codex --global --copy --yes
```

Open a new Codex chat. Use `$wait-for-command` to invoke the skill directly. Codex can also select it when the task matches its description.

### Apply the skill to tests and long commands across projects

To make this the default workflow, add the following line to your global `AGENTS.md` at `$HOME/.codex/AGENTS.md`, or under `$env:CODEX_HOME` if you use a custom Codex home. If you use a nonempty global `AGENTS.override.md`, add it there.

```text
In every local Codex chat on Windows, use $wait-for-command for every test run and for noninteractive console work that may take over five seconds in total.
```

The rule applies on the Windows host where the skill is installed.

### Install without Node.js

This alternative installs the skill into your Codex home and adds the global rule in one step. Choose one installation method to keep a single copy in the skill catalog.

```powershell
git clone https://github.com/AVetrintsev/cdx-waiting-skill.git
Set-Location cdx-waiting-skill
pwsh -NoProfile -File ./install.ps1
```

## Use it

Codex waits for quick tests inline. For longer jobs it [chooses delivery at launch](wait-for-command/SKILL.md#choose-delivery-for-each-job). You can also specify your preference.

| Delivery | When Codex uses it | What happens |
| --- | --- | --- |
| `notify` | A result could change the current work, especially during parallel checks | A tool notification reaches the active turn. Reading the result with `--receive` keeps it out of the chat queue. |
| `queue` | The current turn can finish before the result is handled | A Windows relay queues the result and requests resumption. This is the default for older calls without a delivery option. |

If Codex finishes its other work first, it waits for the result in the current turn. An armed Windows relay covers an early end to that turn. In `notify` mode it skips progress messages and waits up to two minutes after the worker exits for confirmation from the originating chat. If confirmation is missing, it makes one queue attempt. A late read can overlap that attempt, so Codex checks the job ID before processing callbacks.

Codex reads the result, fixes test failures within the task's scope, and reruns the affected checks before reporting back. See [test runs](wait-for-command/SKILL.md#test-runs).

Ask Codex to run a sequence or wait for a condition. For example:

> Use $wait-for-command to check whether MyApp is running every three seconds for up to two minutes. End the turn as soon as the job is armed and report the result when it comes back.

The worker runs under the normal permissions for console commands. In `queue` mode, the Windows notifier sends “Задание ещё выполняется” to the originating chat every 2 hours 15 minutes while the worker runs. It sends one completion message when the worker exits. Each message requests chat resumption through the local Codex CLI. The client may ask for approval to launch the notifier. Progress attempts are recorded in `progress.jsonl` beside the notifier's `delivery.json`. A resume warning can accompany a successfully queued message.

The callback includes the exit status and paths to the trace. The job directory under `.scratch/codex-wait/` contains `trace.zip`, `console.log`, and `result.json`. The archive includes the full combined stdout/stderr and a manifest with arguments, timings, exit codes, and step boundaries. Treat these local files as sensitive if the command's arguments or output contain secrets.

See [the skill](wait-for-command/SKILL.md) for dispatch and recovery, and [the status-check guide](wait-for-command/references/wait-conditions.md) for process checks, exit codes, and deadlines.
