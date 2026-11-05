"""Force a docs lookup before risky commands. Never force the result to be accepted.

Framework sketch of a gate used with several coding agents. Agent-specific adapters
call pre_check() and record_failure(). The matching rules are short examples; a real
list needs tuning against your own command history.

Docs: https://code.claude.com/docs/en/hooks.md
"""

from __future__ import annotations

import json
import os
import re
import shlex
from pathlib import Path

STATE_DIR = Path(os.environ.get("KB_GATE_STATE", "~/.cache/kb-gate")).expanduser()
QUERY_RE = re.compile(r"\bkb-query\b")

CATEGORIES = {
    "install": re.compile(r"\b(?:apt(?:-get)?\s+install|pip\s+install|npm\s+(?:i|install)\s+-g|uv\s+tool\s+install)\b"),
    "change": re.compile(r"\b(?:sed\s+-i|systemctl\s+(?:restart|reload)|nft\s+(?:add|delete|flush))\b"),
}
PRECHECK_RE = re.compile(r"\b(?:apt(?:-get)?\s+-s|nft\s+-c|sshd\s+-t|nginx\s+-t)\b")
# Everyday failures here say little about a knowledge gap.
NO_FAIL_TRACK = {"cat", "cd", "echo", "false", "grep", "ls", "test", "true"}

HINT = (
    "Look it up first: kb-query \"<software + version + exact option>\". "
    "Treat the result as evidence. What to do with it is your call."
)


def _state_file(session: str) -> Path:
    return STATE_DIR / (re.sub(r"[^\w-]", "_", session) + ".json")


def _load(session: str) -> dict:
    try:
        return json.loads(_state_file(session).read_text())
    except (OSError, ValueError):
        return {"cleared": [], "failed": [], "pending": ""}


def _save(session: str, state: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    _state_file(session).write_text(json.dumps(state))


def programs(cmd: str) -> list[str]:
    """First word of each pipeline segment. Good enough for a sketch."""
    found = []
    for part in re.split(r"&&|\|\||[;|\n]", cmd):
        try:
            words = shlex.split(part)
        except ValueError:
            words = part.split()
        if words:
            found.append(os.path.basename(words[0]))
    return found


def record_failure(session: str, cmd: str) -> None:
    if QUERY_RE.search(cmd):
        return
    state = _load(session)
    tracked = [p for p in programs(cmd) if p not in NO_FAIL_TRACK]
    state["failed"] = sorted(set(state["failed"]) | set(tracked))
    _save(session, state)


def pre_check(session: str, cmd: str) -> tuple[str, str]:
    """Return ("allow", "") or ("deny", reason)."""
    state = _load(session)

    # The gate checks that a query happened. It does not read the answer.
    if QUERY_RE.search(cmd):
        if state["pending"].startswith("failed:"):
            state["failed"] = [p for p in state["failed"] if p != state["pending"][7:]]
        elif state["pending"]:
            state["cleared"].append(state["pending"])
        else:
            state["cleared"] = list(CATEGORIES)
            state["failed"] = []
        state["pending"] = ""
        _save(session, state)
        return "allow", ""

    if PRECHECK_RE.search(cmd):
        return "allow", ""

    for program in programs(cmd):
        if program in state["failed"]:
            state["pending"] = f"failed:{program}"
            _save(session, state)
            return "deny", f"`{program}` failed earlier in this session. {HINT}"

    for name, pattern in CATEGORIES.items():
        if name not in state["cleared"] and pattern.search(cmd):
            state["pending"] = name
            _save(session, state)
            return "deny", f"This looks like a `{name}` command. {HINT}"

    return "allow", ""
