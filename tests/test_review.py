"""Tests of what surrounds the reviewer. The agent itself is a stand-in that prints its arguments."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_factory as base  # noqa: E402

from factory import review  # noqa: E402
from factory.common import ROOT  # noqa: E402

FOUND = {"severity": "blocking", "place": "calc.py:2", "problem": "wrong for 2", "evidence": "add(2, 2) gave 3, not 4"}


def answer(*findings: dict, verdict: str = "reject", **more: object) -> dict:
    body = {"verdict": verdict, "summary": "s", "findings": list(findings)}
    return {"subtype": "success", "is_error": False, "total_cost_usd": 0.4, "structured_output": body} | more


class Review(base.Repo):
    def test_the_reviewer_gets_the_issue_and_the_staged_change(self) -> None:
        patch = self.patch({"ext/calc.py": base.NEW, "ext/tests/test_calc.py": base.TEST})
        task = review.prepare(self.repo, patch, "Solve issue #5. Data below.\n\nTitle: add is wrong\n")
        self.assertIn("Title: add is wrong", task)
        self.assertNotIn("Solve issue", task)
        staged = base.sh(self.repo, "diff", "--cached", "--name-only", "HEAD").split()
        self.assertEqual(staged, ["ext/calc.py", "ext/tests/test_calc.py"])

    def test_the_repair_gets_the_change_and_only_what_blocks(self) -> None:
        patch = self.patch({"ext/calc.py": base.NEW})
        found = review.read(answer(FOUND, FOUND | {"severity": "note", "problem": "a taste"}))
        task = review.repair(self.repo, patch, "Solve issue #5. Data below.\n\nTitle: add is wrong\n", found)
        self.assertEqual((self.repo / "ext/calc.py").read_text(), base.NEW)
        self.assertIn("1. calc.py:2: wrong for 2", task)
        self.assertIn("Title: add is wrong", task)
        self.assertNotIn("a taste", task)

    def test_only_a_shown_problem_rejects(self) -> None:
        self.assertEqual(review.read(answer(FOUND))["verdict"], "reject")
        self.assertEqual(review.read(answer(FOUND, verdict="approve"))["verdict"], "reject")
        self.assertEqual(review.read(answer())["verdict"], "approve")
        doubt = review.read(answer(FOUND | {"evidence": " "}))
        self.assertEqual((doubt["verdict"], doubt["findings"][0]["severity"]), ("approve", "note"))

    def test_no_answer_is_no_verdict(self) -> None:
        for bad in ({}, answer(FOUND, is_error=True), answer(FOUND, subtype="error_max_budget_usd")):
            self.assertIsNone(review.read(bad)["verdict"])

    def test_the_reviewer_has_no_edit_tool_and_its_own_form(self) -> None:
        tools = self.tmp / "bin"
        tools.mkdir()
        fake = tools / "claude"
        fake.write_text(f"#!{sys.executable}\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n")
        fake.chmod(0o755)
        (self.repo / "AGENTS.md").write_text("rules")
        (self.tmp / "task.md").write_text("task")
        for prompt, editor in (("coder", True), ("single", True), ("reviewer", False)):
            env = os.environ | {"PATH": f"{tools}:{os.environ['PATH']}", "PROMPT": prompt}
            command = [ROOT / "agent/run.sh", "coach-mcp-for-garmin", self.repo, self.tmp / "task.md", self.tmp / "out"]
            subprocess.run(command, env=env, check=True, capture_output=True)
            args = json.loads((self.tmp / "out").read_text())
            with self.subTest(prompt=prompt):
                self.assertEqual("Edit" in args[args.index("--tools") + 1], editor)
                self.assertEqual("--allowedTools" in args, editor)
                schema = json.loads(args[args.index("--json-schema") + 1])
                self.assertEqual("verdict" in schema["properties"], not editor)


if __name__ == "__main__":
    unittest.main()
