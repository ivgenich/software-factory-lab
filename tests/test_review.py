"""Tests of what surrounds the reviewer. The agent itself is a stand-in that prints its arguments."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_factory as base  # noqa: E402

from factory import review  # noqa: E402
from factory.common import ROOT  # noqa: E402

FOUND = {
    "severity": "blocking",
    "place": "calc.py:2",
    "problem": "wrong for 2",
    "evidence": "add(2, 2) gave 3, not 4",
    "test": "",
}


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
        self.assertEqual(review.read(answer(verdict="approve"))["verdict"], "approve")
        both = review.read(answer(FOUND | {"evidence": " "}, FOUND))
        self.assertEqual([f["severity"] for f in both["findings"]], ["note", "blocking"])
        self.assertEqual(both["verdict"], "reject")

    def fails(self, bad: object, why: str) -> None:
        found = review.read(bad)
        self.assertIsNone(found["verdict"])
        self.assertEqual(review.judged(found)[0], review.REVIEW_FAILED)
        self.assertIn(why, review.judged(found)[1])

    def test_the_three_outcomes(self) -> None:
        note = FOUND | {"severity": "note", "evidence": ""}
        self.assertEqual(review.judged(review.read(answer(note, verdict="approve"))), (review.APPROVED, ""))
        self.assertEqual(review.judged(review.read(answer(FOUND))), (review.BLOCKED, ""))
        self.fails({}, "time was up")
        self.fails(answer(is_error=True), "ended with an error")
        self.fails(answer(verdict="approve", is_error=None), "ended with an error")
        self.fails(answer(verdict="approve", subtype="error_max_budget_usd"), "share of the budget")

    def test_a_blocking_problem_without_evidence_is_no_approval(self) -> None:
        for verdict in ("approve", "reject"):
            self.fails(answer(FOUND | {"evidence": " "}, verdict=verdict), "no evidence")
        self.fails(answer(), "without a blocking problem")

    def test_an_answer_in_another_form_is_a_failed_review(self) -> None:
        good = answer(verdict="approve")["structured_output"]
        shapes = (
            None, [], "approve", {}, {"verdict": "approve"}, good | {"more": 1}, good | {"verdict": "yes"},
            good | {"verdict": []}, good | {"summary": " "}, good | {"summary": None}, good | {"findings": None},
            good | {"findings": {}}, good | {"findings": ["text"]}, good | {"findings": [{"severity": "note"}]},
            good | {"findings": [FOUND | {"severity": "critical"}]}, good | {"findings": [FOUND | {"evidence": None}]},
        )  # fmt: skip
        for form in shapes:
            with self.subTest(form=form):
                self.fails(answer(structured_output=form), "its answer" if not isinstance(form, dict) else "")
        for whole in ([], "text", None):
            with self.subTest(whole=whole):
                self.fails(whole, "no readable answer")

    def test_a_stored_review_that_does_not_add_up_is_a_failed_one(self) -> None:
        approved, blocked = review.read(answer(verdict="approve")), review.read(answer(FOUND))
        for bad in ({}, {"verdict": "approve"}, approved | {"findings": [FOUND]}, blocked | {"findings": []}):
            with self.subTest(bad=bad):
                self.assertEqual(review.judged(bad)[0], review.REVIEW_FAILED)

    def test_the_read_step_without_a_usable_file_writes_the_reason(self) -> None:
        file, out, output = self.tmp / "answer.json", self.tmp / "out/review.json", self.tmp / "output"
        for text in (None, "", '{"subtype": "succ', "[]"):
            if text is not None:
                file.write_text(text)
            with (
                self.subTest(text=text),
                mock.patch.object(sys, "argv", ["review", "read", "--answer", str(file), "--out", str(out)]),
                mock.patch.dict("os.environ", {"GITHUB_OUTPUT": str(output)}),
            ):
                review.main()
                self.assertIn("no readable answer", json.loads(out.read_text())["reason"])
        self.assertEqual(output.read_text(), "verdict=\n" * 4)

    def test_a_failed_review_is_a_red_job_after_its_upload(self) -> None:
        agent = (ROOT / ".github/workflows/agent.yml").read_text("utf-8")
        red = "if: ${{ !cancelled() && inputs.role == 'reviewer' && steps.read.outputs.verdict == '' }}"
        self.assertIn(red, agent)
        self.assertLess(agent.index("name: ${{ inputs.role }}\n          path: out"), agent.index(red))
        self.assertIn("overwrite: true", agent)
        line = (ROOT / ".github/workflows/line.yml").read_text("utf-8")
        jobs = dict(re.findall(r"^  ([a-z-]+):\n((?:(?:    .*)?\n)+)", line, re.MULTILINE))
        for job in ("prove", "repair", "lessons"):
            self.assertIn("if: ${{ !cancelled() && needs.review.outputs.verdict == 'reject' }}", jobs[job])
        self.assertIn("needs.review.outputs.verdict != ''", jobs["release-note"])
        self.assertIn("if: ${{ !cancelled() && needs.intake.result == 'success' }}", jobs["preview"])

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
