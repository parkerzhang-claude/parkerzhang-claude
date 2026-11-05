#!/usr/bin/env python3
"""Claude Code adapter for gate_core. Run as: claude_code_adapter.py pre|post|failure

Fails open: a crash allows the command, so a gate bug cannot stop the session. That favors
availability and makes this a workflow aid, not a security boundary. High-risk production
actions need separate permissions, approval or a fail-closed control.

Docs: https://code.claude.com/docs/en/hooks.md
Rollback: remove the three hook entries from settings.json.
"""

import json
import sys

import gate_core


def main() -> None:
    data = json.load(sys.stdin)
    cmd = (data.get("tool_input") or {}).get("command") or ""
    session = data.get("session_id") or "default"
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if not cmd:
        return

    if mode == "failure":
        gate_core.record_failure(session, cmd)
    elif mode == "post":
        gate_core.record_query(session, cmd)
    elif mode == "pre":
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
