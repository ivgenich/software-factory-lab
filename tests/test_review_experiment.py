"""Tests of the reviewer's experiment on a small repository. No network and no AI."""

from __future__ import annotations

import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_factory as base  # noqa: E402

from factory import experiment, review_experiment  # noqa: E402

PLAN = review_experiment.load("002")


class Plan(unittest.TestCase):
    def test_every_case_has_both_kinds(self) -> None:
        rows = review_experiment.matrix(PLAN)
        self.assertEqual(len(rows), 20)
        for case in range(1, 11):
            self.assertIn(str(case), PLAN["wrong"])
            self.assertTrue(review_experiment.wrong_patch("002", case).stat().st_size)
            self.assertIn("Title: ", review_experiment.issue("002", case))

    def test_case_1_has_its_own_issue(self) -> None:
        self.assertNotEqual(review_experiment.issue("002", 1), experiment.case_task("001", 1))
        self.assertEqual(review_experiment.issue("002", 2), experiment.case_task("001", 2))

    def test_report(self) -> None:
        found = {"severity": "blocking", "place": "a:1", "problem": "breaks | on 2", "evidence": "ran it"}
        cost = {"cost_usd": 0.5, "turns": 9}
        text = review_experiment.table(
            PLAN,
            [
                {"case": 1, "kind": "wrong", "verdict": "reject", "findings": [found]} | cost,
                {"case": 1, "kind": "right", "verdict": "approve", "findings": []} | cost,
                {"case": 2, "kind": "right", "verdict": None, "findings": [], "cost_usd": None, "turns": None},
            ],
        )
        self.assertIn("| right | 2 | 0 | 1 | 1 | $0.50 |", text)
        self.assertIn("| wrong | 1 | 1 | 0 | 0 | $0.50 |", text)
        self.assertIn("blocking: breaks / on 2", text)


class Prepare(base.Repo):
    def test_both_kinds_are_staged_and_not_named(self) -> None:
        fix = self.tmp / "fix"
        shutil.copytree(self.repo, fix)
        (fix / "ext/calc.py").write_text(base.NEW)
        wrong = self.patch({"ext/calc.py": base.OLD.replace("-", "*")})
        for kind, code in (("right", base.NEW), ("wrong", base.OLD.replace("-", "*"))):
            with self.subTest(kind=kind), mock.patch.object(review_experiment, "wrong_patch", return_value=wrong):
                task = review_experiment.prepare("002", 1, kind, self.repo, fix)
                self.assertEqual((self.repo / "ext/calc.py").read_text(), code)
                self.assertEqual(base.sh(self.repo, "diff", "--cached", "--name-only").split(), ["ext/calc.py"])
                self.assertNotIn(PLAN["wrong"]["1"], json.dumps(task))
                self.assertNotIn(f"{kind} change", task)
            base.sh(self.repo, "reset", "-q", "--hard")

    def test_a_case_as_the_files_of_a_run(self) -> None:
        (self.tmp / "review.json").write_text("{}")
        review_experiment.as_run("002", 5, self.tmp, self.tmp / "out")
        self.assertTrue((self.tmp / "out/coder/change.patch").read_text().startswith("diff --git"))
        self.assertRegex((self.tmp / "out/intake/run.json").read_text(), r'"base_sha": "[0-9a-f]{40}"')
        self.assertTrue((self.tmp / "out/reviewer/review.json").exists())


if __name__ == "__main__":
    unittest.main()
