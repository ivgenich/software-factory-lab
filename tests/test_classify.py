"""Tests of what surrounds the classifier and of its experiment. No network and no AI."""

from __future__ import annotations

import unittest
from unittest import mock

from factory import classify, classify_experiment, experiment

PLAN = experiment.load("005")
OLDER = [{"number": 3, "title": "t", "text": "x"}]


def answer(kind: str, of: int = 0, **more: object) -> dict:
    said = {"kind": kind, "duplicate_of": of, "reason": "r"}
    return {"subtype": "success", "is_error": False, "total_cost_usd": 0.01, "structured_output": said} | more


class Classify(unittest.TestCase):
    def test_only_older_issues_are_shown(self) -> None:
        rows = [{"number": n, "title": "t", "body": "a\n" * 999} for n in (1, 5, 9)]
        rows += [{"number": 2, "title": "t", "body": None, "pull_request": {}}]
        got = classify.others(rows, 5)
        self.assertEqual([o["number"] for o in got], [1])
        self.assertEqual(len(got[0]["text"]), classify.SHOWN)

    def test_a_duplicate_needs_an_original_from_the_list(self) -> None:
        self.assertEqual(classify.read(answer("duplicate", 3), OLDER, False)["duplicate_of"], 3)
        for bad in (0, 4):
            self.assertIsNone(classify.read(answer("duplicate", bad), OLDER, False)["kind"])

    def test_thanks_needs_a_reply(self) -> None:
        self.assertEqual(classify.read(answer("thanks"), OLDER, True)["kind"], "thanks")
        self.assertIsNone(classify.read(answer("thanks"), OLDER, False)["kind"])

    def test_no_answer_is_no_kind(self) -> None:
        for bad in ({}, answer("bug", is_error=True), answer("bug", subtype="error_max_budget_usd")):
            self.assertIsNone(classify.read(bad, OLDER, True)["kind"])


class Experiment(unittest.TestCase):
    def test_the_wanted_answers_can_be_given(self) -> None:
        for case in PLAN["cases"]:
            with self.subTest(case["case"]):
                seen = classify_experiment.older(PLAN, case["case"])
                got = classify.read(answer(case["want"][0], case.get("of", 0)), seen, bool(case.get("talk")))
                self.assertTrue(classify_experiment.right(case, got))
                self.assertNotIn(case["why"], classify_experiment.task(PLAN, case["case"]))

    def test_it_stops_before_the_money_is_gone(self) -> None:
        dear = {"case": 1, "kind": "bug", "duplicate_of": 0, "reason": "", "cost_usd": 0.05}
        with mock.patch.object(classify_experiment, "ask", return_value=dear):
            rows = classify_experiment.run(PLAN | {"stop_usd": 1})
        self.assertEqual(len(rows), 20)

    def test_table(self) -> None:
        row = {"duplicate_of": 0, "reason": "a | b", "cost_usd": 0.01}
        text = classify_experiment.table(
            PLAN,
            [
                row | {"case": 1, "kind": "bug"},
                row | {"case": 2, "kind": "duplicate", "duplicate_of": 1},
                row | {"case": 18, "kind": "duplicate", "duplicate_of": 3},
                row | {"case": 19, "kind": None, "cost_usd": None},
            ],
        )
        self.assertIn("| to go on | 2 | 1 | 1 | 0 |", text)
        self.assertIn("| to end | 2 | 1 | 1 | 1 |", text)
        self.assertIn("$0.030, 1 answers without", text)
        self.assertIn("a / b", text)


if __name__ == "__main__":
    unittest.main()
