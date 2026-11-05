"""Run: python3 framework/tests/test_gate.py (uses temporary directories)."""

import fcntl
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "hooks"), str(ROOT / "kb-gateway")]

import gate_core  # noqa: E402
import kb_gate  # noqa: E402
import passages_skeleton  # noqa: E402


def query(session, text='kb-query "x"'):
    """A query as hooks see it: allowed first, recorded after it succeeds."""
    assert gate_core.pre_check(session, text)[0] == "allow"
    gate_core.record_query(session, text)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        gate_core.STATE_DIR = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_plain_command_allowed(self):
        self.assertEqual(gate_core.pre_check("s", "ls -la")[0], "allow")

    def test_install_denied_until_query_then_allowed(self):
        self.assertEqual(gate_core.pre_check("s", "pip install ruff")[0], "deny")
        query("s")
        self.assertEqual(gate_core.pre_check("s", "pip install ruff")[0], "allow")

    def test_text_mentioning_the_query_earns_nothing(self):
        for fake in ("echo kb-query", "grep kb-query notes.txt", "true # kb-query"):
            self.assertEqual(gate_core.pre_check("s", fake)[0], "allow")
            gate_core.record_query("s", fake)
        self.assertEqual(gate_core.pre_check("s", "pip install ruff")[0], "deny")

    def test_query_that_failed_earns_nothing(self):
        gate_core.pre_check("s", "pip install ruff")
        self.assertEqual(gate_core.pre_check("s", 'kb-query "ruff"')[0], "allow")
        gate_core.record_failure("s", 'kb-query "ruff"')  # no record_query: the query failed
        self.assertEqual(gate_core.pre_check("s", "pip install ruff")[0], "deny")

    def test_risky_command_cannot_hide_behind_a_query(self):
        for mixed in ('kb-query "x"; pip install ruff', 'kb-query "x" && pip install ruff'):
            self.assertEqual(gate_core.pre_check("s", mixed)[0], "deny")

    def test_query_after_deny_clears_only_that_category(self):
        gate_core.pre_check("s", "pip install ruff")
        query("s")
        self.assertEqual(gate_core.pre_check("s", "sed -i s/a/b/ conf")[0], "deny")

    def test_proactive_query_covers_session_by_design(self):
        query("s")
        self.assertEqual(gate_core.pre_check("s", "pip install ruff")[0], "allow")
        self.assertEqual(gate_core.pre_check("s", "sed -i s/a/b/ conf")[0], "allow")

    def test_failed_program_denied_on_rerun(self):
        gate_core.record_failure("s", "curl https://example.invalid")
        self.assertEqual(gate_core.pre_check("s", "curl https://example.invalid")[0], "deny")
        query("s", 'kb-query "curl error 6"')
        self.assertEqual(gate_core.pre_check("s", "curl https://example.invalid")[0], "allow")

    def test_everyday_failure_not_tracked(self):
        gate_core.record_failure("s", "grep nothing file")
        self.assertEqual(gate_core.pre_check("s", "grep nothing file")[0], "allow")

    def test_precheck_allowed(self):
        self.assertEqual(gate_core.pre_check("s", "apt-get -s install nginx")[0], "allow")

    def test_sessions_are_separate(self):
        query("a")
        self.assertEqual(gate_core.pre_check("b", "pip install ruff")[0], "deny")

    def test_known_gap_exit_code_hidden_by_suffix(self):
        """A command ending in `; echo EXIT:$?` exits 0, so no failure event reaches the gate."""
        self.assertEqual(gate_core.pre_check("s", "curl https://example.invalid; echo EXIT:$?")[0], "allow")


class AdapterTests(unittest.TestCase):
    def run_adapter(self, mode, command, state_dir):
        return subprocess.run(
            [sys.executable, str(ROOT / "hooks" / "claude_code_adapter.py"), mode],
            input=json.dumps({"session_id": "s", "tool_input": {"command": command}}),
            capture_output=True, text=True, check=True,
            env={**os.environ, "KB_GATE_STATE": state_dir},
        ).stdout

    def test_deny_json_shape(self):
        with tempfile.TemporaryDirectory() as d:
            out = json.loads(self.run_adapter("pre", "pip install ruff", d))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_failure_then_deny(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_adapter("failure", "curl x", d), "")
            self.assertIn('"deny"', self.run_adapter("pre", "curl x", d))

    def test_post_records_query(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn('"deny"', self.run_adapter("pre", "pip install ruff", d))
            self.run_adapter("post", 'kb-query "ruff"', d)
            self.assertEqual(self.run_adapter("pre", "pip install ruff", d), "")

    def test_bad_input_allows(self):
        p = subprocess.run(
            [sys.executable, str(ROOT / "hooks" / "claude_code_adapter.py"), "pre"],
            input="not json", capture_output=True, text=True, check=False,
        )
        self.assertEqual((p.returncode, p.stdout), (0, ""))


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.log = d / "gate.log"
        self.script = d / "tool.py"
        self.patches = [
            mock.patch.object(kb_gate, "LOG", str(self.log)),
            mock.patch.object(kb_gate, "SLOT_DIR", str(d / "slots")),
            mock.patch.object(kb_gate, "ALLOW", {"tool": str(self.script)}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def call(self, command):
        out = mock.Mock(buffer=io.BytesIO())
        with mock.patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": command}), \
                mock.patch.object(sys, "argv", ["kb_gate.py", "claude"]), \
                mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", io.StringIO()):
            return kb_gate.main(), out.buffer.getvalue()

    def test_allowed_command_runs_and_logs_size(self):
        self.script.write_text("print('hello')")
        rc, out = self.call("tool")
        self.assertEqual((rc, out.strip()), (0, b"hello"))
        self.assertIn("who=claude cmd=tool rc=0", self.log.read_text())

    def test_denied_command_never_logged_raw(self):
        rc, _ = self.call("cat secret-token-value")
        self.assertEqual(rc, 1)
        self.assertNotIn("secret-token-value", self.log.read_text())

    def test_too_long_denied(self):
        self.assertEqual(self.call("tool " + "x" * kb_gate.MAX_COMMAND_CHARS)[0], 1)

    def test_output_capped(self):
        self.script.write_text("import sys\nwhile True: sys.stdout.write('x' * 65536)")
        with mock.patch.object(kb_gate, "MAX_OUTPUT_BYTES", 1000):
            rc, out = self.call("tool")
        self.assertEqual((rc, len(out)), (1, 1000))
        self.assertIn("limit=output", self.log.read_text())

    def test_timeout_kills_child(self):
        self.script.write_text("import time\ntime.sleep(30)")
        with mock.patch.object(kb_gate, "TIMEOUT_SECONDS", 0.3):
            self.assertEqual(self.call("tool")[0], 1)
        self.assertIn("limit=timeout", self.log.read_text())

    def test_busy_when_all_slots_taken(self):
        self.script.write_text("print('x')")
        os.makedirs(kb_gate.SLOT_DIR)
        held = []
        for i in range(kb_gate.MAX_PARALLEL):
            f = open(os.path.join(kb_gate.SLOT_DIR, f"slot-{i}"), "w")  # noqa: SIM115
            fcntl.flock(f, fcntl.LOCK_EX)
            held.append(f)
        self.assertEqual(self.call("tool")[0], 75)
        for f in held:
            f.close()
        self.assertEqual(self.call("tool")[0], 0)


class PassageTests(unittest.TestCase):
    def test_output_stays_inside_budget(self):
        hits = [{"url": f"https://docs.example/{i}", "version": "v1", "text": "x" * 5000} for i in range(10)]
        out = passages_skeleton.build_response(hits)
        self.assertLessEqual(len(json.dumps(out)), passages_skeleton.BUDGET)
        self.assertTrue(out["dropped"] > 0)
        self.assertTrue(out["passages"][0]["truncated"])

    def test_cut_extends_to_close_code_block(self):
        text = "a" * 890 + "\n```bash\ninstall --flag\n```\nrest " + "b" * 2000
        cut = passages_skeleton.cut_passage(text)
        self.assertEqual(cut.count("```"), 2)
        self.assertLessEqual(len(cut), passages_skeleton.PASSAGE_HARD_MAX)


if __name__ == "__main__":
    unittest.main()
