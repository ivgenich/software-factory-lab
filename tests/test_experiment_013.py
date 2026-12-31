"""The plan of experiment 13: old changes of several projects, shown notes counted apart. No network and no AI."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory import experiment, history_experiment  # noqa: E402
from factory.common import ROOT, load_target  # noqa: E402

PLAN = experiment.load("013")
FOLDER = experiment.folder("013")
MOST_USD = 15


class Plan(unittest.TestCase):
    def test_the_two_rounds_have_every_case_once_and_stay_under_the_stop(self) -> None:
        rows = [row for name in ("price", "rest") for row in history_experiment.matrix(PLAN, name)]
        self.assertEqual(sorted(row["case"] for row in rows), list(range(1, 14)))
        self.assertLessEqual(sum(row["stop_usd"] for row in PLAN["rounds"].values()), MOST_USD)
        self.assertTrue(experiment.has_room(PLAN, "price", ["cost-1-notes-0.9"]))
        self.assertTrue(experiment.has_room(PLAN, "rest", [f"cost-{n}-notes-0.8" for n in range(9)]))

    def test_no_case_was_reviewed_before(self) -> None:
        old = {case["fix"] for name in ("009", "011") for case in experiment.load(name)["cases"]}
        self.assertFalse(old & {case["fix"] for case in PLAN["cases"]})

    def test_every_target_has_settings_that_work_and_an_issue(self) -> None:
        for case in PLAN["cases"]:
            with self.subTest(case["case"]):
                own = (FOLDER / "targets" / f"{case['target']}.json").is_file()
                folder = FOLDER / "targets" if own else ROOT / "targets"
                with mock.patch.dict("os.environ", {"TARGET_DIR": str(folder)}):
                    self.assertEqual(load_target(case["target"])["repo"], case["repo"])
                self.assertTrue(experiment.case_task("013", case["case"]))

    def test_it_runs_as_the_line_does(self) -> None:
        self.assertEqual(PLAN["effort"], "medium")

    def test_a_shown_note_is_counted_apart(self) -> None:
        later = PLAN["cases"][0]["later"][0]["commit"][:8]
        note = {"severity": "note", "runs": {"change": "failed", "now": "passed"}, "same_as": [later]}
        row = {"case": 1, "verdict": "approve", "cost_usd": 0.5, "findings": [note]}
        self.assertIn("| 0 | 0 | 0 of 1 | 1 of 1 | 0 |", history_experiment.table(PLAN, [row]))


if __name__ == "__main__":
    unittest.main()
