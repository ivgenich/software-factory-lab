"""Tests of the experiment runner on a small repository. No network and no AI."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_factory as base  # noqa: E402

from factory import experiment  # noqa: E402

PLAN = experiment.load("001")
HIDDEN = base.TEST
WRONG = "def add(a, b):\n    return 3 if a == 1 else a - b\n"
STRICT = HIDDEN.replace("add(1, 2), 3)", "add(2, 2), 4)")
OTHER = HIDDEN.replace("add(1, 2), 3)", "add(0, 0), 0)")


class Plan(unittest.TestCase):
    def test_rounds(self) -> None:
        pilot, full = experiment.matrix(PLAN, "pilot"), experiment.matrix(PLAN, "full")
        self.assertEqual((len(pilot), len(full)), (6, 60))
        self.assertLess(len(full), 256)  # GitHub's limit for one matrix
        self.assertEqual({row["prompt"] for row in pilot}, {"single", "coder"})

    def test_every_case_has_an_issue_that_does_not_name_its_commit(self) -> None:
        for case in PLAN["cases"]:
            text = experiment.case_task("001", case["case"])
            self.assertIn("Title: ", text)
            self.assertNotIn(case["fix"][:7], text)

    def test_the_round_stops_before_its_limit(self) -> None:
        self.assertEqual(
            experiment.spent(["cost-1-line-1-0.3512", "cost-2-line-1-unknown", "build-3-line-1"], 2), 2.3512
        )
        self.assertTrue(experiment.has_room(PLAN, "pilot", ["cost-1-line-1-2.0"]))
        self.assertFalse(experiment.has_room(PLAN, "pilot", ["cost-1-line-1-2.1"]))

    def test_no_round_before_the_prediction_is_approved(self) -> None:
        argv = ["x", "matrix", "--experiment", "001", "--round", "pilot"]
        with (
            mock.patch.object(sys, "argv", argv),
            mock.patch.object(experiment, "APPROVED", "nobody wrote this"),
            self.assertRaisesRegex(SystemExit, "Not started"),
        ):
            experiment.main()


class Grade(base.Repo):
    def setUp(self) -> None:
        super().setUp()
        (self.repo / "ext/tests/test_other.py").write_text(OTHER)
        base.sh(self.repo, "add", ".")
        base.sh(self.repo, "commit", "-qm", "more")
        self.fix = self.tmp / "fix"
        shutil.copytree(self.repo, self.fix, ignore=shutil.ignore_patterns(".git"))
        (self.fix / "ext/calc.py").write_text(base.NEW)
        (self.fix / "ext/tests/test_calc.py").write_text(STRICT)
        self.run_dir = self.tmp / "run"
        self.run_dir.mkdir()

    def grade(self, files: dict[str, str | None], variant: str, status: str = "done") -> dict:
        self.patch(files).rename(self.run_dir / "change.patch")
        base.sh(self.repo, "reset", "-q", "--hard")
        (self.run_dir / "result.json").write_text(json.dumps({"status": status}))
        (self.run_dir / "cost.json").write_text(json.dumps({"cost_usd": 0.3, "turns": 9}))
        args = argparse.Namespace(
            case=1, variant=variant, repeat=1, repo=self.repo, fix=self.fix, run=self.run_dir, out=None
        )
        with mock.patch.object(experiment, "load_target", return_value=self.target):
            return experiment.grade(PLAN, args)

    def test_a_right_fix(self) -> None:
        row = self.grade({"ext/calc.py": base.NEW, "ext/tests/test_calc.py": HIDDEN}, "line")
        self.assertTrue(row["opened"] and row["correct"] and row["gate_ok"])
        self.assertEqual(row["code_lines"], 2)

    def test_a_wrong_fix_with_a_test_of_its_own_still_counts_as_wrong(self) -> None:
        row = self.grade({"ext/calc.py": WRONG, "ext/tests/test_calc.py": HIDDEN}, "line")
        self.assertEqual((row["opened"], row["correct"], row["hidden_failed"]), (True, False, ["test_calc.py"]))

    def test_without_a_proof_only_the_single_agent_opens_it(self) -> None:
        self.assertFalse(self.grade({"ext/calc.py": base.NEW}, "line")["opened"])
        row = self.grade({"ext/calc.py": base.NEW}, "single")
        self.assertTrue(row["opened"] and row["correct"])

    def test_breaking_another_module_is_wrong(self) -> None:
        broken = "def add(a, b):\n    return 4 if a else 1\n"
        row = self.grade({"ext/calc.py": broken}, "single")
        self.assertEqual((row["correct"], row["others_failed"]), (False, ["test_other.py"]))

    def test_changing_or_deleting_tests_does_not_help(self) -> None:
        row = self.grade({"ext/calc.py": WRONG, "ext/tests/test_other.py": None}, "single")
        self.assertFalse(row["correct"])

    def test_no_change(self) -> None:
        row = self.grade({}, "single", "needs_info")
        self.assertEqual((row["ran"], row["opened"], row["correct"]), (True, False, False))

    def test_a_usable_case(self) -> None:
        args = argparse.Namespace(case=1, repo=self.repo, fix=self.fix)
        with mock.patch.object(experiment, "load_target", return_value=self.target):
            experiment.check(PLAN, args)
            (self.fix / "ext/calc.py").write_text(WRONG)
            with self.assertRaisesRegex(SystemExit, "not usable"):
                experiment.check(PLAN, args)

    def test_the_report_counts(self) -> None:
        good = self.grade({"ext/calc.py": base.NEW, "ext/tests/test_calc.py": HIDDEN}, "line")
        missing = good | {"variant": "single", "ran": False, "cost_usd": None}
        text = experiment.table([good, missing])
        self.assertIn("| line | 1 | 1 | 0 | 0 | 0 | $0.30 | $0.30 |", text)
        self.assertIn("1 runs did not start", text)


if __name__ == "__main__":
    unittest.main()
