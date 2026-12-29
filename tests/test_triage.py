"""Tests of what surrounds triage and of its experiment. No network and no AI."""

from __future__ import annotations

import unittest

from factory import experiment, triage, triage_experiment
from factory.common import ROOT

PLAN = experiment.load("003")


def answer(said: dict, **more: object) -> dict:
    return (
        {"subtype": "success", "is_error": False, "total_cost_usd": 0.1, "num_turns": 4}
        | {"structured_output": said}
        | more
    )


class Read(unittest.TestCase):
    def test_triage_and_the_coder_are_read_alike(self) -> None:
        said = {"decision": "needs_info", "reason": "r", "place": "a.py:1", "question": "1. which?"}
        self.assertEqual(triage.read(answer(said))["decision"], "needs_info")
        coder = {"summary": "s", "question": ""}
        self.assertEqual(triage.read(answer(coder | {"status": "done"}))["decision"], "go")
        self.assertEqual(triage.read(answer(coder | {"status": "no_change"}))["decision"], "no_change")

    def test_no_answer_is_no_decision(self) -> None:
        said = {"decision": "go", "reason": "r", "place": "", "question": ""}
        for bad in ({}, answer(said, is_error=True), answer(said, subtype="error_max_budget_usd")):
            self.assertIsNone(triage.read(bad)["decision"])


class Plan(unittest.TestCase):
    def test_the_coder_gets_only_what_should_stop(self) -> None:
        rows = triage_experiment.matrix(PLAN)
        self.assertEqual(sorted(r["case"] for r in rows if r["agent"] == "triage"), list(range(1, 21)))
        self.assertEqual(sorted(r["case"] for r in rows if r["agent"] == "coder"), list(range(11, 21)))

    def test_a_round_can_be_finished_from_a_case_on(self) -> None:
        self.assertEqual({r["case"] for r in triage_experiment.matrix(PLAN, 14)}, set(range(14, 21)))

    def test_a_task_does_not_say_what_we_want(self) -> None:
        for case in PLAN["cases"]:
            text = triage_experiment.task(PLAN, case["case"])
            self.assertTrue(text.startswith(f"Solve issue #{case['case']}."))
            self.assertNotIn(case["why"], text)

    def test_report(self) -> None:
        row = {"reason": "a | b", "turns": 3, "cost_usd": 0.1}
        text = triage_experiment.table(
            PLAN,
            [
                row | {"case": 1, "agent": "triage", "decision": "go"},
                row | {"case": 2, "agent": "triage", "decision": "needs_info"},
                row | {"case": 14, "agent": "triage", "decision": "needs_info"},
                row | {"case": 14, "agent": "coder", "decision": None, "cost_usd": None},
            ],
        )
        self.assertIn("| triage | real bugs | 2 | 1 | 1 | - | 0 | $0.20 |", text)
        self.assertIn("| triage | to stop | 1 | 0 | 1 | 0 | 0 | $0.10 |", text)
        self.assertIn("| coder | to stop | 1 | 0 | 0 | 0 | 1 | $0.00 |", text)
        self.assertIn("a / b", text)

    def test_its_files_are_there(self) -> None:
        for name in ("triage.md", "triage.schema.json"):
            self.assertTrue((ROOT / "agent" / name).exists())


if __name__ == "__main__":
    unittest.main()
