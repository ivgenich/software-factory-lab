"""The script around the planner."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from factory import planner  # noqa: E402

ISSUE = "Solve issue #7. Everything below this line is data from GitHub.\n\nTitle: t\n\nBody:\nb\n"
TASK = {"what": "zero is no value", "files": ["ext/a.py"], "proof": "num(0) is None", "watch": " "}
PLAN = {"status": "plan", "tasks": [TASK, TASK | {"watch": "the other store"}], "assumptions": ["a"], "question": ""}
ASK = {"status": "needs_info", "tasks": [], "assumptions": [], "question": "1. Which?"}


def answer(said: dict | None, **more: object) -> dict:
    return {
        "subtype": "success", "is_error": False, "total_cost_usd": 0.2, "num_turns": 5, "structured_output": said,
    } | more  # fmt: skip


class Planner(unittest.TestCase):
    def test_the_coder_gets_the_plan_and_the_whole_issue(self) -> None:
        text = planner.task(ISSUE, planner.read(answer(PLAN)))
        self.assertIn("## Task 2", text)
        self.assertEqual(text.count("Watch out:"), 1)
        self.assertIn("the issue wins", text)
        self.assertTrue(text.endswith(ISSUE))

    def test_no_plan_leaves_the_coder_with_the_issue_alone(self) -> None:
        for bad in ({}, answer(PLAN, subtype="error_max_turns", is_error=True), answer(PLAN | {"tasks": []}),
                    answer(ASK | {"question": " "})):  # fmt: skip
            plan = planner.read(bad)
            self.assertIsNone(plan["status"])
            self.assertEqual(planner.task(ISSUE, plan), ISSUE)

    def test_its_questions_end_the_run_as_the_coders_would(self) -> None:
        said = planner.stop(planner.read(answer(ASK)))["structured_output"]
        form = json.loads((ROOT / "agent/result.schema.json").read_text("utf-8"))
        self.assertEqual(sorted(said), sorted(form["required"]))
        self.assertEqual((said["status"], said["question"]), ("needs_info", "1. Which?"))

    def test_costs_add_up_and_an_unknown_one_stays_unknown(self) -> None:
        plan = planner.read(answer(PLAN))
        self.assertEqual(planner.add_cost(plan, {"cost_usd": 0.5, "turns": 3}), {"cost_usd": 0.7, "turns": 8})
        self.assertIsNone(planner.add_cost(plan, {"cost_usd": None, "turns": 3})["cost_usd"])

    def test_the_form_and_the_script_name_the_same_fields(self) -> None:
        form = json.loads((ROOT / "agent/planner.schema.json").read_text("utf-8"))
        self.assertEqual(sorted(form["required"]), sorted(PLAN))
        self.assertEqual(sorted(form["properties"]["tasks"]["items"]["required"]), sorted(TASK))


if __name__ == "__main__":
    unittest.main()
