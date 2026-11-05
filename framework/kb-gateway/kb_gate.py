#!/usr/bin/env python3
"""SSH forced command: agents reach the docs service with a narrow allowlist and a logged identity.

Each agent has its own key. authorized_keys carries the identity:
    restrict,command="/path/to/kb_gate.py claude" ssh-ed25519 AAAA... agent-claude

Arguments are split with shlex and passed as a list, so no shell is involved.
The log records who called what and how many characters came back, which is the
number needed to see the context cost per agent.
"""

import datetime
import os
import re
import shlex
import subprocess
import sys

ALLOW = {"passages": "/path/to/passages_skeleton.py"}
LOG = os.environ.get("KB_GATE_LOG", "/var/log/kb/gate.log")


def write_log(line: str) -> None:
    ts = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    try:
        with open(LOG, "a") as f:
            f.write(f"{ts} {line}\n")
    except OSError:
        pass


def main() -> int:
    who = sys.argv[1] if len(sys.argv) > 1 and re.fullmatch(r"[a-z0-9_-]{1,20}", sys.argv[1]) else "unknown"
    raw = os.environ.get("SSH_ORIGINAL_COMMAND", "")
    try:
        argv = shlex.split(raw)
    except ValueError:
        argv = []

    if not argv or argv[0] not in ALLOW:
        write_log(f"who={who} denied cmd={raw[:200]!r}")
        print("only allowed: " + " | ".join(ALLOW), file=sys.stderr)
        return 1

    start = datetime.datetime.now(datetime.UTC)
    proc = subprocess.run([sys.executable, ALLOW[argv[0]], *argv[1:]], stdout=subprocess.PIPE, check=False)
    sys.stdout.buffer.write(proc.stdout)
    wall = (datetime.datetime.now(datetime.UTC) - start).total_seconds()
    chars = len(proc.stdout.decode("utf-8", "replace"))
    write_log(f"who={who} cmd={argv[0]} rc={proc.returncode} out_chars={chars} wall={wall:.1f}s")
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
