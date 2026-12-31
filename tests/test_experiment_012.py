"""The plan of experiment 12: the 19 old changes again, at high effort. No network and no AI."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory import experiment, history_experiment  # noqa: E402

PLAN = experiment.load("012")
APPROVED_USD = 25


class Plan(unittest.TestCase):
    def test_the_cases_are_those_of_experiments_9_and_11(self) -> None:
        for case in PLAN["cases"]:
            name, _, number = case["from"].partition("-")
            old = experiment.find(experiment.load(name), int(number))
            for key in ("before", "fix", "python", "later"):
                self.assertEqual(case[key], old[key])
            texts = [
                (experiment.folder(folder) / "issues" / f"{n:02}.md").read_text("utf-8")
                for folder, n in (("012", case["case"]), (name, int(number)))
            ]
            self.assertEqual(*texts)
        self.assertEqual(len({case["from"] for case in PLAN["cases"]}), 19)

    def test_the_two_rounds_have_every_case_once(self) -> None:
        rows = [row for name in ("price", "rest") for row in history_experiment.matrix(PLAN, name)]
        self.assertEqual(sorted(row["case"] for row in rows), list(range(1, 20)))
        self.assertEqual({row["arm"] for row in rows}, {"high"})

    def test_both_rounds_stay_under_what_the_owner_approved(self) -> None:
        self.assertLessEqual(sum(row["stop_usd"] for row in PLAN["rounds"].values()), APPROVED_USD)
        self.assertTrue(experiment.has_room(PLAN, "price", []))
        self.assertTrue(experiment.has_room(PLAN, "rest", [f"cost-{n}-high-1.0000" for n in range(15)]))

    def test_the_workflow_gives_the_agent_the_effort(self) -> None:
        text = (experiment.ROOT / ".github/workflows/experiment-history.yml").read_text("utf-8")
        self.assertEqual(PLAN["effort"], "high")
        self.assertRegex(text, re.escape("EFFORT: ${{ needs.plan.outputs.effort }}"))


if __name__ == "__main__":
    unittest.main()
