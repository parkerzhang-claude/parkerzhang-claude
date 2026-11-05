#!/usr/bin/env python3
"""Claude Code adapter for gate_core. Run as: claude_code_adapter.py pre|failure

A crash allows the command, so a gate bug cannot stop the session.
Docs: https://code.claude.com/docs/en/hooks.md
Rollback: remove the two hook entries from settings.json.
"""

import json
import sys

import gate_core


def main() -> None:
    data = json.load(sys.stdin)
    cmd = (data.get("tool_input") or {}).get("command") or ""
    session = data.get("session_id") or "default"
    if not cmd:
        return

    if sys.argv[1:] == ["failure"]:
        gate_core.record_failure(session, cmd)
        return

    decision, reason = gate_core.pre_check(session, cmd)
    if decision == "deny":
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"kb gate error, allowing: {e!r}", file=sys.stderr)
