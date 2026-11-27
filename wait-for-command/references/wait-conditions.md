# Wait for a condition

If the application offers a blocking command that exits on completion, submit that command as a step. For a known running Windows PID, a PowerShell step can call `Wait-Process -Id 1234 -ErrorAction Stop`. To query whether an application is present or ready, submit the bundled `wait_until.py` as one step of the normal handoff.

For example, wait up to two minutes for a process named MyApp to appear. Use the actual executable's process name. In the dispatch example from `SKILL.md`, use this `steps` value:

```js
steps: [[
    "python", "-I", runtime.waitUntil, "--timeout", "120", "--interval", "3", "--",
    "pwsh", "-NoProfile", "-Command",
    "try { if ([Diagnostics.Process]::GetProcessesByName('MyApp').Length) { exit 0 }; exit 1 } catch { Write-Error $_; exit 2 }",
]],
```

For an application's status CLI, replace the command after `--` with its read-only status query. Map its documented states to exit codes in a small script if necessary. For example, a CLI may exit zero for every successful query while its JSON still says `starting`. In that case inspect the JSON and exit zero only for the desired state.

| Probe outcome | What the executor does |
| --- | --- |
| Exit 0 | Marks the condition ready and runs the next plan step |
| Exit 1 by default | Waits the selected interval and probes again |
| Other exit | Stops immediately and returns that exit code |
| Total deadline | Stops the current probe and returns 124 |

Set `--pending-exit N` if the CLI uses another code for pending. Use the user's deadline when given. Every probe's output, exit code when available and the terminal result go into the same trace. The timeout also bounds a hung probe. Supply only a status query for the repeated command. Put any action that changes the application in its own one-time plan step.
