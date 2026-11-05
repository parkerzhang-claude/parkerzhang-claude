"""Run: python3 framework/tests/test_gate.py (uses a temporary state directory)."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "hooks"), str(ROOT / "kb-gateway")]

import gate_core
import passages_skeleton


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
        self.assertEqual(gate_core.pre_check("s", 'kb-query "ruff install"')[0], "allow")
        self.assertEqual(gate_core.pre_check("s", "pip install ruff")[0], "allow")

    def test_query_after_deny_clears_only_that_category(self):
        gate_core.pre_check("s", "pip install ruff")
        gate_core.pre_check("s", 'kb-query "ruff install"')
        self.assertEqual(gate_core.pre_check("s", "sed -i s/a/b/ conf")[0], "deny")

    def test_proactive_query_clears_all(self):
        gate_core.pre_check("s", 'kb-query "anything"')
        self.assertEqual(gate_core.pre_check("s", "pip install ruff")[0], "allow")
        self.assertEqual(gate_core.pre_check("s", "sed -i s/a/b/ conf")[0], "allow")

    def test_failed_program_denied_on_rerun(self):
        gate_core.record_failure("s", "curl https://example.invalid")
        self.assertEqual(gate_core.pre_check("s", "curl https://example.invalid")[0], "deny")
        gate_core.pre_check("s", 'kb-query "curl error 6"')
        self.assertEqual(gate_core.pre_check("s", "curl https://example.invalid")[0], "allow")

    def test_everyday_failure_not_tracked(self):
        gate_core.record_failure("s", "grep nothing file")
        self.assertEqual(gate_core.pre_check("s", "grep nothing file")[0], "allow")

    def test_precheck_allowed(self):
        self.assertEqual(gate_core.pre_check("s", "apt-get -s install nginx")[0], "allow")

    def test_sessions_are_separate(self):
        gate_core.pre_check("a", 'kb-query "x"')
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

    def test_bad_input_allows(self):
        p = subprocess.run(
            [sys.executable, str(ROOT / "hooks" / "claude_code_adapter.py"), "pre"],
            input="not json", capture_output=True, text=True, check=False,
        )
        self.assertEqual((p.returncode, p.stdout), (0, ""))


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
