import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(new URL("../wait-for-command/scripts/bridge.js", import.meta.url), "utf8");
const load = Function("tools", "text", "notify", "yield_control", "return (" + source + ")");
const runtime = { thread: "current", runner: "C:/run.py", relay: "C:/relay.ps1" };
const job = { workdir: "C:/project", steps: [["build"]] };

function host({ rejectRelay = false } = {}) {
    const calls = [], output = [], notices = [];
    const tools = {
        async exec_command(options) {
            calls.push(options);
            if (calls.length === 1) return { session_id: 7 };
            if (rejectRelay) throw new Error("relay unavailable");
            const args = options.cmd.split(" ");
            const id = args[args.indexOf("-JobId") + 1];
            const mode = args.includes("-Notify") ? "notify" : "queue";
            const receipt = { job: id, thread: runtime.thread, state: "armed", mode, delivery: "journal" };
            return { exit_code: 0, output: JSON.stringify(receipt) };
        },
    };
    const run = load(tools, value => output.push(value), value => notices.push(value), async () => {});
    return { run, tools, calls, output, notices };
}

test("notify follows a live worker, joins split output and preserves the step exit code", async () => {
    const { run, tools, calls, output, notices } = host();
    let reads = 0;
    tools.write_stdin = async ({ session_id, chars }) => {
        assert.equal(session_id, 7);
        assert.equal(chars, "");
        assert.equal(output[0].state, "watching");
        assert.equal(notices.length, 0);
        const receipt = JSON.stringify({ job: output[0].job, thread: runtime.thread });
        if (++reads === 1) return { session_id: 7, output: receipt + '\r\n{"exit_' };
        return { exit_code: 1, output: 'code":3010}\r\n' };
    };
    await run(runtime, { ...job, delivery: "notify" });
    assert.equal(reads, 2);
    assert.equal(calls.length, 2);
    assert.equal(calls[0].sandbox_permissions, undefined);
    assert.deepEqual(output[0].fallback, { state: "armed", delivery: "journal" });
    assert.equal(notices.length, 1);
    assert.equal(notices[0].job, output[0].job);
    assert.equal(notices[0].state, "completed");
    assert.equal(notices[0].exit_code, 3010);
    assert.equal(notices[0].trace, output[0].directory + "\\trace.zip");
    assert.ok(notices[0].receive.endsWith("--receive " + output[0].job));
});

test("a missing or foreign runner receipt cannot confirm completion or register another relay", async () => {
    for (const thread of [null, "other"]) {
        const { run, tools, calls, output, notices } = host();
        tools.write_stdin = async () => ({
            exit_code: 0,
            output: thread ? JSON.stringify({ thread, job: output[0].job }) + '\n{"exit_code":0}' : "",
        });
        await run(runtime, { ...job, delivery: "notify" });
        assert.equal(calls.length, 2);
        assert.deepEqual(notices.map(n => n.state), ["unconfirmed"]);
    }
});

test("a failed watch reports the existing session without rerunning the worker", async () => {
    const { run, tools, calls, notices } = host();
    tools.write_stdin = async () => { throw new Error("session unavailable"); };
    await run(runtime, { ...job, delivery: "notify" });
    assert.equal(calls.length, 2);
    assert.equal(notices[0].state, "watch_failed");
    assert.equal(notices[0].session_id, 7);
});

test("unavailable fallback is visible and the cell still reports the original worker", async () => {
    const { run, tools, calls, output, notices } = host({ rejectRelay: true });
    tools.write_stdin = async () => ({
        exit_code: 0,
        output: JSON.stringify({ thread: runtime.thread, job: output[0].job }) + '\n{"exit_code":0}',
    });
    await run(runtime, { ...job, delivery: "notify" });
    assert.equal(output[0].fallback.state, "unconfirmed");
    assert.equal(calls.length, 2);
    assert.deepEqual(notices.map(n => n.state), ["completed"]);
});

test("explicit queue and legacy jobs register exactly one relay and never notify", async () => {
    for (const options of [{ delivery: "queue" }, {}]) {
        const { run, calls, output, notices } = host();
        await run(runtime, { ...job, ...options });
        assert.equal(calls.length, 2);
        assert.ok(calls[1].cmd.includes(runtime.relay));
        assert.equal(calls[1].sandbox_permissions, "require_escalated");
        assert.deepEqual(output.map(n => n.state), ["armed"]);
        assert.equal(output[0].mode, "queue");
        assert.equal(notices.length, 0);
    }
});

test("invalid or unsupported delivery fails before starting work", async () => {
    const { tools, calls } = host();
    const run = load(tools, null, undefined, null);
    await assert.rejects(run(runtime, { ...job, delivery: "typo" }), /delivery/);
    await assert.rejects(run(runtime, { ...job, delivery: "notify" }), /notify/);
    assert.equal(calls.length, 0);
});
