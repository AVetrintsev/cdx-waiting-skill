"""Run an argv plan in the caller's working directory and preserve its console output."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def save(directory, result):
    pending = directory / "result.tmp"
    pending.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    pending.replace(directory / "result.json")


def read_plan():
    steps = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    if not isinstance(steps, list) or not steps:
        raise ValueError("Supply a nonempty array of commands")
    for argv in steps:
        if not isinstance(argv, list) or not argv or not all(
            isinstance(arg, str) and "\0" not in arg for arg in argv
        ) or not argv[0]:
            raise ValueError("Each command needs an executable and string arguments")
    return steps


def job_directory(job_id):
    if not re.fullmatch(r"[a-z0-9]+-[a-z0-9]+", job_id):
        raise ValueError("Invalid job ID")
    return Path.cwd() / ".scratch" / "codex-wait" / job_id


def receive(job_id):
    directory = job_directory(job_id)
    if not (directory / "trace.zip").is_file():
        raise ValueError("Result is incomplete")
    manifest = (directory / "result.json").read_text(encoding="utf-8")
    result = json.loads(manifest)
    if result["job"] != job_id or result["thread"] != os.environ["CODEX_THREAD_ID"]:
        raise ValueError("Receipt identity mismatch")
    if result["state"] not in ("succeeded", "failed"):
        raise ValueError("Result is incomplete")
    print(manifest, flush=True)
    # Only the receiving turn calls this, never the worker or the notifying cell.
    (directory / "received").touch()


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--receive":
        for job_id in sys.argv[2:]:
            receive(job_id)
        return 0

    steps = read_plan()
    job_id = sys.argv[1] if len(sys.argv) == 2 else str(uuid4().hex) + "-job"
    if len(sys.argv) > 2:
        raise ValueError("Supply at most one job ID")
    directory = job_directory(job_id)
    directory.mkdir(mode=0o700, parents=True)
    (directory / ".gitignore").write_text("*\n", encoding="ascii")
    thread = os.environ["CODEX_THREAD_ID"]
    receipt = {"directory": str(directory), "pid": os.getpid(), "job": job_id, "thread": thread}
    result = {
        **receipt, "cwd": str(Path.cwd()), "started": timestamp(), "state": "running",
        "steps": [{"argv": argv, "state": "pending"} for argv in steps],
    }
    exit_code = 0
    with (directory / "console.log").open("wb", buffering=0) as trace:
        save(directory, result)
        print(json.dumps(receipt), flush=True)
        for step in result["steps"]:
            step.update(state="running", started=timestamp(), byte_start=trace.tell())
            save(directory, result)
            try:
                exit_code = subprocess.run(
                    step["argv"], stdin=subprocess.DEVNULL, stdout=trace,
                    stderr=subprocess.STDOUT, check=False,
                ).returncode
            except OSError as error:
                step["error"] = str(error)
                exit_code = 127
            except KeyboardInterrupt:
                step["error"] = "Interrupted"
                exit_code = 130
            step.update(
                state="succeeded" if exit_code == 0 else "failed",
                finished=timestamp(), exit_code=exit_code, byte_end=trace.tell(),
            )
            if exit_code:
                break
    for step in result["steps"]:
        if step["state"] == "pending":
            step["state"] = "skipped"
    result.update(state="succeeded" if exit_code == 0 else "failed",
                  finished=timestamp(), exit_code=exit_code)
    save(directory, result)
    archive = directory / "trace.tmp"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=1) as bundle:
        for name in ("result.json", "console.log"):
            bundle.write(directory / name, name)
    archive.replace(directory / "trace.zip")
    print(json.dumps({"exit_code": exit_code}), flush=True)
    return exit_code if 0 <= exit_code <= 255 else 1


if __name__ == "__main__":
    sys.exit(main())
