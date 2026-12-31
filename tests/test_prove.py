"""The reviewer's tests, run by a script: what counts as shown, and where the result goes. No AI, no network."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_factory import NEW, OLD, TEST, Repo, sh  # noqa: E402
from test_review import FOUND, answer  # noqa: E402

from factory import experiment, proof_experiment, prove, report, review, review_experiment  # noqa: E402

HEAD = "import random, unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n"
ZERO = "    def test_control(self):\n        self.assertEqual(add(0, 0), 0)\n\n"
SUM = "    def test_sum(self):\n        self.assertEqual(add(2, 2), 4)\n"
HALF = "def add(a, b):\n    return a + b if a < 2 else 0\n"  # right for the coder's test, wrong for 2 + 2


class Prove(Repo):
    def proved(self, source: str, code: str = HALF, **more: object) -> dict:
        patch = self.patch({"ext/calc.py": code, "ext/tests/test_calc.py": TEST})
        found = {"findings": [FOUND | {"test": source} | more]}
        with contextlib.redirect_stdout(io.StringIO()):
            return prove.prove(patch, found, self.repo, self.target)[0]

    def test_a_failing_test_with_a_control_shows_the_problem(self) -> None:
        row = self.proved(HEAD + ZERO + SUM)
        self.assertEqual((row["state"], row["before"], row["finding"]), ("shown", "failed", 1))

    def test_a_test_that_raises_shows_it_too(self) -> None:
        row = self.proved(HEAD + ZERO + "    def test_sum(self):\n        1 / add(2, 2)\n", more=1)
        self.assertEqual(row["state"], "shown")

    def test_something_that_worked_before(self) -> None:
        less = "    def test_less(self):\n        self.assertEqual(add(2, 2), 0)\n"
        self.assertEqual(self.proved(HEAD + ZERO + less, NEW)["before"], "passed")

    def test_the_repair_makes_it_pass(self) -> None:
        self.assertEqual(self.proved(HEAD + ZERO + SUM, NEW)["state"], "gone")

    def test_a_broken_test_shows_nothing(self) -> None:
        coin = "    def test_coin(self):\n        self.assertEqual(add(2, 2), random.random())\n"
        turn = "        os.rmdir('../made') if os.path.exists('../made') else (os.mkdir('../made'), 1 / 0)\n"
        flaky = "import os\n" + HEAD + ZERO + "    def test_f(self):\n" + turn
        for name, source, reason in (
            ("no control", HEAD + SUM, "no test of it passes"),
            ("import", "import nothing_here\n" + HEAD + ZERO + SUM, "could not be loaded"),
            ("syntax", "def (", "could not be loaded"),
            ("empty", "x = 1\n", "ran no test"),
            (
                "setup",
                HEAD + "    @classmethod\n    def setUpClass(cls):\n        1 / 0\n\n" + ZERO,
                "could not be loaded",
            ),
            ("flaky", flaky, "two runs differ"),
            ("nothing", " ", "no test was given"),
            ("long", "#" * 30_000, "too long"),
            ("only luck", HEAD + coin, "no test of it passes"),
        ):
            with self.subTest(name):
                row = self.proved(source)
                sh(self.repo, "reset", "-q", "--hard")
                for made in (self.repo / "ext/tests").glob("test_review_finding_*.py"):
                    made.unlink()
                self.assertEqual(row["state"], "unclear", row)
                self.assertIn(reason, row["reason"])

    def test_subtests_count_as_one_test(self) -> None:
        sub = "    def test_sub(self):\n        for n in (2, 3):\n            with self.subTest(n=n):\n"
        source = HEAD + ZERO + sub + "                self.assertEqual(add(n, n), 2 * n)\n"
        self.assertEqual(self.proved(source)["state"], "shown")


class Words(Repo):
    def test_the_coder_gets_the_test_that_shows_it(self) -> None:
        found = review.read(answer(FOUND | {"severity": "note"}, FOUND | {"test": SUM}, FOUND | {"test": ""}))
        proof = {"findings": [{"finding": 2, "state": "shown"}, {"finding": 3, "state": "unclear"}]}
        task = review.repair(self.repo, self.patch({"ext/calc.py": NEW}), "Solve\n\nTitle: t\n", found, proof)
        self.assertIn("A script ran this test on your change, and it fails:\n\n```python\n" + SUM, task)
        self.assertEqual(task.count("No test shows this one"), 1)

    def test_a_note_that_its_test_shows_goes_to_the_coder_and_on_the_page(self) -> None:
        found = review.read(answer(FOUND | {"severity": "note", "test": SUM}, verdict="approve"))
        proof = {"findings": [{"finding": 1, "state": "shown", "before": "failed"}]}
        task = review.repair(self.repo, self.patch({"ext/calc.py": NEW}), "Solve\n\nTitle: t\n", found, proof)
        self.assertIn("A script ran this test on your change, and it fails:", task)
        text = "\n".join(report.reviewed(review.promoted(found, proof), False, proof))
        self.assertIn("The reviewer called this a note.", text)

    def test_the_pull_request_says_what_was_shown(self) -> None:
        found = review.read(answer(FOUND, FOUND, FOUND))
        rows = [
            {"finding": 1, "state": "shown", "before": "passed"},
            {"finding": 2, "state": "unclear", "reason": "why"},
        ]
        after = {"findings": [{"finding": 1, "state": "gone"}]}
        text = "\n".join(report.reviewed(found, True, {"findings": rows}, after))
        self.assertIn("it failed, and passed on the old code. After the repair it passes now.", text)
        self.assertIn("No test shows this: why.", text)
        still = "\n".join(report.reviewed(found, True, {"findings": rows}, {"findings": rows}))
        self.assertIn("IT STILL FAILS", still)
        self.assertEqual("\n".join(report.reviewed(found, False)).count("ran a test"), 0)


class Experiment(Repo):
    def test_wrong_changes_come_first(self) -> None:
        kinds = [row["kind"] for row in proof_experiment.matrix(experiment.load("008"))]
        self.assertEqual(kinds, ["wrong"] * 10 + ["right"] * 10)

    def test_the_second_round_repairs_only_the_rejected_right_changes(self):
        plan = experiment.load("008")
        rows = proof_experiment.matrix(plan, "right")
        self.assertEqual([(r["case"], r["kind"]) for r in rows], [(c, "right") for c in (1, 2, 6, 8, 9, 10)])
        self.assertTrue(experiment.has_room(plan, "right", ["cost-repair-1-right-0.6", "cost-repair-2-right-2.4"]))
        self.assertFalse(experiment.has_room(plan, "right", ["cost-repair-1-right-0.6", "cost-repair-2-right-2.5"]))

    def test_a_grade_and_its_table(self) -> None:
        run = self.tmp / "run"
        (run / "repair").mkdir(parents=True)
        said = review.read(answer(FOUND | {"test": HEAD + ZERO + SUM}))
        proof = {
            "findings": [{"finding": 1, "severity": "blocking", "state": "shown", "reason": "", "before": "failed"}]
        }
        good = self.patch({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST})
        for name, value in (
            ("review.json", said),
            ("proof.json", proof),
            ("repair/cost.json", {"cost_usd": 0.5}),
            ("repair/result.json", {"status": "done"}),
        ):
            (run / name).write_text(json.dumps(value))
        (run / "repair/change.patch").write_text(good.read_text())
        fix = self.tmp / "fix"
        experiment.copy(self.repo, fix)
        (fix / "ext/calc.py").write_text(NEW)
        (fix / "ext/tests/test_calc.py").write_text(TEST)
        with (
            mock.patch.object(proof_experiment, "load_target", return_value=self.target),
            mock.patch.object(review_experiment, "shown", return_value=None),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            row = proof_experiment.grade(experiment.load("008"), 5, "wrong", self.repo, fix, run)
        self.assertEqual((row["repair"]["correct"], row["repair"]["gate_ok"]), (True, True))
        self.assertEqual(row["repair"]["proof"][0]["state"], "gone")
        self.assertEqual((self.repo / "ext/calc.py").read_text(), OLD)
        self.assertIn("| wrong | 1 | 1 | 1 | 1 | 1 | $0.90 |", proof_experiment.table([row]))


if __name__ == "__main__":
    unittest.main()
