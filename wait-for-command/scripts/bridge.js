async function runWithCallback(runtime, job) {
    const { delivery = "queue" } = job;
    if (delivery !== "notify" && delivery !== "queue") {
        throw new Error('Choose delivery "notify" or "queue"');
    }
    if (delivery === "notify" && typeof notify !== "function") {
        throw new Error('This host lacks notify(). Choose delivery "queue" before launching.');
    }
    if (!/^(?:[A-Za-z]:[\\/]|[\\/]{2})/.test(job.workdir) ||
        !Array.isArray(job.steps) || !job.steps.length ||
        !job.steps.every(argv => Array.isArray(argv) && argv.length && argv[0] &&
            argv.every(value => typeof value === "string" && !value.includes("\0")))) {
        throw new Error("Supply an absolute Windows working directory and executable/argument arrays");
    }
    const id = Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 13).padEnd(11, "0");
    const directory = job.workdir.replaceAll("/", "\\").replace(/\\+$/, "") + "\\.scratch\\codex-wait\\" + id;
    const plan = JSON.stringify(job.steps).replace(/[\u0085\u2028\u2029]/g,
        char => "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));
    const cmd = [
        "$runner = @'", runtime.runner, "'@",
        "$OutputEncoding = [System.Text.UTF8Encoding]::new($false)",
        "@'", plan, "'@ | python -I $runner " + id, "exit $LASTEXITCODE",
    ].join("\n");
    const running = tools.exec_command({
        cmd, workdir: job.workdir, yield_time_ms: 1000, max_output_tokens: 1200,
        ...(job.justification && {
            sandbox_permissions: "require_escalated", justification: job.justification,
        }),
    }).catch(error => ({ exit_code: 1, output: String(error) }));

    const quote = path => "'" + path.replace(/['\u2018\u2019\u201a\u201b]/g, char => char + char) + "'";

    async function watchInTurn(fallback) {
        const jobInfo = { job: id, thread: runtime.thread, directory, mode: delivery };
        text({ ...jobInfo, state: "watching", fallback });
        await yield_control();
        let worker = await running;
        let output = worker.output || "";
        try {
            while (worker.session_id != null && worker.exit_code == null) {
                worker = await tools.write_stdin({
                    session_id: worker.session_id, chars: "", yield_time_ms: 300000,
                });
                output += worker.output || "";
            }
        } catch (error) {
            notify({ ...jobInfo, state: "watch_failed", session_id: worker.session_id, reason: String(error) });
            return;
        }
        // run.py prints the original step exit code only after publishing trace.zip.
        const lines = output.trim().split(/\r?\n/);
        let receipt, result;
        try {
            receipt = JSON.parse(lines.at(-2));
            result = JSON.parse(lines.at(-1));
        } catch { /* Missing or incomplete runner output is not a command result. */ }
        if (receipt?.job !== id || receipt.thread !== runtime.thread || !Number.isInteger(result?.exit_code)) {
            notify({ ...jobInfo, state: "unconfirmed", reason: output || "Missing runner receipt" });
            return;
        }
        notify({
            ...jobInfo, state: "completed", exit_code: result.exit_code, trace: directory + "\\trace.zip",
            receive: "python -I -X utf8 " + quote(runtime.runner) + " --receive " + id,
        });
    }

    if (job.justification) {
        // The host may wait for a human decision before starting an elevated step.
        const worker = await running;
        if (worker.exit_code != null && !worker.output?.includes('"directory"')) {
            text({ job: id, state: "start_failed", reason: worker.output });
            return;
        }
    }
    // Relay registration only reads the receipt and notifies the thread from its environment.
    // The plan is visible to the ordinary shell approval path above.
    const inTurn = delivery === "notify";
    const registration = await tools.exec_command({
        cmd: "pwsh -NoProfile -File " + quote(runtime.relay) + " -JobId " + id + (inTurn ? " -Notify" : ""),
        workdir: job.workdir, yield_time_ms: 30000, max_output_tokens: 1200,
        sandbox_permissions: "require_escalated",
        justification: inTurn
            ? "Разрешить резервную доставку результата " + id +
              " в этот чат через очередь Codex, если чтение не подтвердится за две минуты после завершения?"
            : "Разрешить уведомителю задания " + id +
            " отправлять в этот чат статус долгого ожидания и итоговый трейс через очередь Codex?",
        prefix_rule: ["pwsh", "-NoProfile", "-File", runtime.relay, "-JobId"],
    }).catch(error => ({ exit_code: 1, output: String(error) }));

    let response = registration;
    let output = response.output || "";
    while (response.session_id != null && response.exit_code == null) {
        response = await tools.write_stdin({ session_id: response.session_id, chars: "", yield_time_ms: 1000 })
            .catch(error => ({ exit_code: 1, output: String(error) }));
        output += response.output || "";
    }
    let receipt;
    if (response.exit_code === 0) {
        try { receipt = JSON.parse(output.trim()); } catch { /* report the actual tool output below */ }
    }
    const armed = receipt?.state === "armed" && receipt.thread === runtime.thread && receipt.job === id;
    if (inTurn) {
        return watchInTurn(armed && receipt.mode === "notify"
            ? { state: "armed", delivery: receipt.delivery }
            : { state: "unconfirmed", reason: output });
    }
    if (!armed) {
        text({ job: id, directory, state: "handoff_failed", reason: output });
        // A rejected relay must not cause the original command to be replayed.
        const worker = await running;
        text({ worker });
        return;
    }
    text(receipt);
    // The two native processes have already started. No tool call after this yield drives delivery.
    await yield_control();
    await running;
}
