#!/usr/bin/env python3
"""SSH forced command: agents reach the docs service with a narrow allowlist and a logged identity.

Each agent has its own key. authorized_keys carries the identity:
    restrict,command="/path/to/kb_gate.py claude" ssh-ed25519 AAAA... agent-claude

Arguments are split with shlex and passed as a list, so no shell is involved.
The log records who called what and how many characters came back, which is the
number needed to see the context cost per agent. It never records the raw command,
which could carry a pasted secret.

The limits guard against bursts: 16 parallel queries once made a 1 GB VM thrash swap for 17 minutes.
Tune them to your machine. Our live gateway deliberately omits them; see framework/README.md.
"""

import datetime
import fcntl
import os
import re
import shlex
import subprocess
import sys
import threading

ALLOW = {"passages": "/path/to/passages_skeleton.py"}
LOG = os.environ.get("KB_GATE_LOG", "/var/log/kb/gate.log")
SLOT_DIR = os.environ.get("KB_GATE_SLOTS", "/run/kb-gate")
MAX_PARALLEL = 4
MAX_COMMAND_CHARS = 1000
MAX_OUTPUT_BYTES = 64 * 1024
TIMEOUT_SECONDS = 60


def write_log(line: str) -> None:
    ts = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    try:
        with open(LOG, "a") as f:
            f.write(f"{ts} {line}\n")
    except OSError:
        print("kb gate: could not write log", file=sys.stderr)


def take_slot():
    """Return an open locked file, or None if all slots are busy. The lock ends with the process."""
    os.makedirs(SLOT_DIR, exist_ok=True)
    for i in range(MAX_PARALLEL):
        f = open(os.path.join(SLOT_DIR, f"slot-{i}"), "w")  # noqa: SIM115
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except OSError:
            f.close()
    return None


def run_limited(argv: list[str]) -> tuple[int, int, str]:
    """Stream output up to the cap. Return (return code, bytes sent, limit hit or "")."""
    proc = subprocess.Popen([sys.executable, *argv], stdout=subprocess.PIPE)
    timed_out = threading.Event()

    def on_timeout():
        timed_out.set()
        proc.kill()

    timer = threading.Timer(TIMEOUT_SECONDS, on_timeout)
    timer.start()
    sent, limit = 0, ""
    try:
        while chunk := proc.stdout.read1(65536):
            room = MAX_OUTPUT_BYTES - sent
            sys.stdout.buffer.write(chunk[:room])
            sent += min(len(chunk), room)
            if len(chunk) > room:
                limit = "output"
                proc.kill()
                break
        sys.stdout.buffer.flush()
        rc = proc.wait()
    finally:
        timer.cancel()
    return rc, sent, "timeout" if timed_out.is_set() else limit


def main() -> int:
    who = sys.argv[1] if len(sys.argv) > 1 and re.fullmatch(r"[a-z0-9_-]{1,20}", sys.argv[1]) else "unknown"
    raw = os.environ.get("SSH_ORIGINAL_COMMAND", "")
    try:
        argv = shlex.split(raw)
    except ValueError:
        argv = []

    if not argv or argv[0] not in ALLOW:
        write_log(f"who={who} denied reason=not_allowed chars={len(raw)}")
        print("only allowed: " + " | ".join(ALLOW), file=sys.stderr)
        return 1
    if len(raw) > MAX_COMMAND_CHARS:
        write_log(f"who={who} denied reason=too_long cmd={argv[0]} chars={len(raw)}")
        print(f"command longer than {MAX_COMMAND_CHARS} characters", file=sys.stderr)
        return 1

    slot = take_slot()
    if slot is None:
        write_log(f"who={who} denied reason=busy cmd={argv[0]}")
        print("busy: run queries one at a time", file=sys.stderr)
        return 75  # EX_TEMPFAIL

    start = datetime.datetime.now(datetime.UTC)
    rc, sent, limit = run_limited([ALLOW[argv[0]], *argv[1:]])
    slot.close()
    wall = (datetime.datetime.now(datetime.UTC) - start).total_seconds()
    write_log(f"who={who} cmd={argv[0]} rc={rc} out_bytes={sent} wall={wall:.1f}s limit={limit or '-'}")
    if limit:
        print(f"stopped: {limit} limit reached", file=sys.stderr)
        return 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
