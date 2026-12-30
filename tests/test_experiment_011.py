"""The plan of experiment 11: fresh changes, each for both reviewers. No network and no AI."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory import experiment, history_experiment  # noqa: E402

PLAN = experiment.load("011")


class Plan(unittest.TestCase):
    def test_every_case_comes_once_for_each_reviewer(self) -> None:
        rows = [(row["case"], row["arm"]) for row in history_experiment.matrix(PLAN)]
        self.assertEqual(rows, [(case, arm) for case in range(1, 7) for arm in ("old", "new")])

    def test_no_change_was_reviewed_before(self) -> None:
        seen = {case["fix"] for name in ("001", "009") for case in experiment.load(name)["cases"]}
        self.assertFalse(seen & {case["fix"] for case in PLAN["cases"]})

    def test_the_task_does_not_hold_the_answer(self) -> None:
        for case in PLAN["cases"]:
            task = experiment.case_task("011", case["case"])
            self.assertNotIn("Claude-Session", task)
            for later in case["later"]:
                self.assertNotIn(later["commit"][:8], task)
                self.assertNotIn(later["problem"], task)

    def test_every_review_fits_under_the_stop_at_the_expected_price(self) -> None:
        self.assertTrue(experiment.has_room(PLAN, "first", [f"cost-{n}-new-0.7000" for n in range(11)]))
        self.assertFalse(experiment.has_room(PLAN, "first", [f"cost-{n}-new-0.7500" for n in range(11)]))

    def test_the_rest_stays_under_the_approved_eleven_dollars(self) -> None:
        self.assertEqual([row["case"] for row in history_experiment.matrix(PLAN, "rest")], [6, 6])
        self.assertTrue(experiment.has_room(PLAN, "rest", []))
        self.assertLess(8.41 + 2 * experiment.cap(PLAN, "rest"), 11)
        self.assertEqual(experiment.cap(PLAN, "first"), 1.5)

    def test_the_table_names_the_reviewer(self) -> None:
        row = {"case": 1, "arm": "old", "verdict": "approve", "cost_usd": 0.5, "findings": []}
        self.assertIn("| 1 old | approve | $0.50 |", history_experiment.table(PLAN, [row]))


if __name__ == "__main__":
    unittest.main()
