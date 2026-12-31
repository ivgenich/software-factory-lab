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
from factory.common import ROOT, load_target  # noqa: E402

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

    def test_the_gate_decides_before_the_reviewer_reads_a_change(self) -> None:
        target = load_target("coach-mcp-for-garmin")
        good = self.patch({"ext/calc.py": base.NEW, "ext/tests/test_calc.py": base.TEST})
        self.assertIn("Title: x", review.prepare(self.repo, good, "Solve\nTitle: x\n", target))
        base.sh(self.repo, "reset", "-q", "--hard")
        for path in (".github/workflows/x.yml", ".factory/x.md"):
            with self.subTest(path), self.assertRaisesRegex(SystemExit, "did not start, because the gate refused"):
                review.prepare(self.repo, self.patch({"ext/calc.py": base.NEW, path: "x"}), "Solve\nTitle: x\n", target)
            base.sh(self.repo, "reset", "-q", "--hard")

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

    def test_a_note_blocks_only_when_its_test_shows_it(self) -> None:
        note = FOUND | {"severity": "note", "test": "a test"}
        found = review.read(answer(note, note | {"problem": "a taste"}, verdict="approve"))
        self.assertEqual(review.judged(found)[0], review.APPROVED)
        for state in ("gone", "unclear"):
            self.assertEqual(review.promoted(found, {"findings": [{"finding": 1, "state": state}]}), found)
        self.assertEqual(review.promoted(found, {}), found)
        raised = review.promoted(found, {"findings": [{"finding": 1, "state": "shown"}]})
        self.assertEqual(review.judged(raised), (review.BLOCKED, ""))
        self.assertEqual([f["severity"] for f in raised["findings"]], ["blocking", "note"])
        self.assertEqual(raised["promoted"], [1])
        # A review that failed stays a failed one, whatever its tests show.
        failed = review.read({})
        self.assertEqual(review.promoted(failed, {"findings": [{"finding": 1, "state": "shown"}]}), failed)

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
        self.assertEqual(output.read_text(), "verdict=\ntests=0\n" * 4)

    def test_a_failed_review_is_a_red_job_after_its_upload(self) -> None:
        agent = (ROOT / ".github/workflows/agent.yml").read_text("utf-8")
        red = "if: ${{ !cancelled() && inputs.role == 'reviewer' && steps.read.outputs.verdict == '' }}"
        self.assertIn(red, agent)
        self.assertLess(agent.index("name: ${{ inputs.role }}\n          path: out"), agent.index(red))
        self.assertIn("overwrite: true", agent)
        line = (ROOT / ".github/workflows/line.yml").read_text("utf-8")
        jobs = dict(re.findall(r"^  ([a-z-]+):\n((?:(?:    .*)?\n)+)", line, re.MULTILINE))
        # Not only after a reject: a note goes the same way once the reviewer's own test shows it.
        for job, note in (("prove", "review.outputs.tests"), ("repair", "prove.outputs.notes"),
                          ("lessons", "prove.outputs.notes")):  # fmt: skip
            self.assertIn(f"(needs.review.outputs.verdict == 'reject' || needs.{note} > 0) }}}}", jobs[job])
            self.assertRegex(jobs[job], rf"    needs: \[.*\b{note.split('.')[0]}\b")
            # The review does not wait for the checks, so what follows it has to ask for both.
            self.assertIn("&& needs.verify.outputs.ok == 'true' &&", jobs[job])
            self.assertRegex(jobs[job], r"    needs: \[.*\bverify\b")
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
