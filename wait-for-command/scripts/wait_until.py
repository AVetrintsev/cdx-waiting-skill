"""Run a read-only status command until ready, failed, or the job deadline expires."""

import argparse
import math
import os
from pathlib import Path
import subprocess
import sys
import time


def duration(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("expected a positive duration in seconds")
    return seconds


def stop_probe(process):
    if os.name == "nt" and process.poll() is None:
        taskkill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
        try:
            subprocess.run([str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if process.poll() is None:
        process.kill()
    process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", required=True, type=duration, help="total seconds including probes")
    parser.add_argument("--interval", default=2.0, type=duration, help="seconds between attempts")
    parser.add_argument("--pending-exit", default=1, type=int, choices=range(1, 256), metavar="1..255")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable and literal arguments")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a status command after --")

    started = time.monotonic()
    deadline = started + args.timeout
    attempt = 0
    while time.monotonic() < deadline:
        attempt += 1
        print(f"[wait] attempt={attempt} elapsed={time.monotonic() - started:.3f}s", flush=True)
        try:
            probe = subprocess.Popen(command, stdin=subprocess.DEVNULL)
        except OSError as error:
            print(f"[wait] launch failed: {error}", file=sys.stderr, flush=True)
            return 127
        try:
            code = probe.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            stop_probe(probe)
            break
        print(f"[wait] probe_exit={code}", flush=True)
        if code != args.pending_exit:
            return code
        time.sleep(max(0.0, min(args.interval, deadline - time.monotonic())))

    print(f"[wait] deadline expired after {args.timeout:g}s", flush=True)
    return 124


if __name__ == "__main__":
    sys.exit(main())
