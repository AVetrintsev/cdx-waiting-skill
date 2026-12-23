"""Exercise the Windows launcher and detached relay with an isolated queue."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from uuid import uuid4


SCRIPTS = Path(__file__).resolve().parents[1] / "wait-for-command" / "scripts"
RUNNER = [sys.executable, "-I", "-X", "utf8", str(SCRIPTS / "run.py")]


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.ledger = self.work / "ledger"
        self.ledger.mkdir()
        self.job = "test-job"
        self.directory = self.work / ".scratch" / "codex-wait" / self.job
        self.env = dict(os.environ, CODEX_THREAD_ID=str(uuid4()), CODEX_APP_RUNTIME_CLI_PATH=sys.executable)
        # Python runs the file named "queue" in the ledger instead of calling Codex.
        (self.ledger / "queue").write_text(
            'import json, sys\nwith open("calls", "a") as f: f.write(json.dumps(sys.argv[1:]) + "\\n")\n'
        )
        source = (SCRIPTS / "relay.ps1").read_text(encoding="utf-8-sig")
        source, count = re.subn(r"(?m)^\$ledger = .*?$", "$ledger = Join-Path $PSScriptRoot 'ledger'", source)
        self.assertEqual(count, 1)
        self.assertIn("$grace.Elapsed.TotalSeconds -lt 120", source)
        source = source.replace("$grace.Elapsed.TotalSeconds -lt 120", "$grace.Elapsed.TotalSeconds -lt 2")
        (self.work / "relay.ps1").write_text(source, encoding="utf-8")

    def run_command(self, command, **options):
        return subprocess.run(command, cwd=self.work, env=self.env, capture_output=True,
                              timeout=15, encoding="utf-8", **options)

    def launch(self, notify=True, running=False):
        wait = """
import time, pathlib
deadline = time.monotonic() + 20
while not pathlib.Path("finish").exists() and time.monotonic() < deadline:
    time.sleep(0.05)
""" if running else ""
        step = wait + "raise SystemExit(23)"
        worker = subprocess.Popen([*RUNNER, self.job], cwd=self.work, env=self.env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, encoding="utf-8")
        self.addCleanup(worker.__exit__, None, None, None)
        worker.stdin.write(json.dumps([[sys.executable, "-I", "-c", step]]))
        worker.stdin.close()
        self.assertEqual(json.loads(worker.stdout.readline())["job"], self.job)
        if not running:
            self.assertEqual(worker.wait(timeout=10), 23)
        self.relay = ["pwsh", "-NoProfile", "-File", "./relay.ps1", "-JobId", self.job]
        if notify:
            self.relay.append("-Notify")
        receipt = json.loads(self.run_command(self.relay, check=True).stdout)
        self.assertEqual(receipt["state"], "armed")
        # The relay writes its last state just before Windows releases its working directory.
        self.addCleanup(self.run_command, [
            "pwsh", "-NoProfile", "-Command",
            f"Wait-Process -Id {int(receipt['notifierPid'])} -Timeout 8 -ErrorAction SilentlyContinue",
        ])
        if running:
            self.assertIsNone(worker.poll())
            self.assertNotEqual(self.run_command([*RUNNER, "--receive", self.job]).returncode, 0)
            self.assertFalse((self.directory / "received").exists())
            # A Windows reader can briefly block the relay's atomic journal update.
            with (self.ledger / "delivery.json").open("rb"):
                (self.work / "finish").touch()
                self.assertEqual(worker.wait(timeout=10), 23)
                time.sleep(0.15)

    def check_delivery(self, state):
        deadline = time.monotonic() + 10
        while True:
            record = json.loads((self.ledger / "delivery.json").read_bytes())
            if record["state"] in ("received", "queued", "failed") or time.monotonic() >= deadline:
                break
            time.sleep(0.05)
        self.assertEqual(record["state"], state, record)
        calls = self.ledger / "calls"
        if state == "received":
            self.assertFalse(calls.exists())
        else:
            [args] = [json.loads(line) for line in calls.read_text().splitlines()]
            self.assertEqual(args[:3], ["--thread", self.env["CODEX_THREAD_ID"], "--message"])
            self.assertIn(self.job, args[3])
            self.assertIn("23", args[3])
            self.assertEqual(args[4:], ["--resume"])

    def test_receiving_manifest_suppresses_fallback(self):
        self.launch()
        received = self.run_command([*RUNNER, "--receive", self.job], check=True)
        self.assertEqual(json.loads(received.stdout)["exit_code"], 23)
        self.check_delivery("received")

    def test_missing_receiver_queues_once_even_with_duplicate_registration(self):
        self.launch(running=True)
        self.assertNotEqual(self.run_command(self.relay).returncode, 0)
        self.check_delivery("queued")

    def test_another_thread_cannot_suppress_delivery(self):
        self.launch()
        original = self.env["CODEX_THREAD_ID"]
        self.env["CODEX_THREAD_ID"] = str(uuid4())
        self.assertNotEqual(self.run_command([*RUNNER, "--receive", self.job]).returncode, 0)
        self.env["CODEX_THREAD_ID"] = original
        self.assertFalse((self.directory / "received").exists())
        self.check_delivery("queued")

    def test_legacy_queue(self):
        self.launch(notify=False)
        self.check_delivery("queued")


if __name__ == "__main__":
    unittest.main()
