"""Tests of the experiment on old changes. No network and no AI."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory import experiment, history_experiment  # noqa: E402

PLAN = experiment.load("009")
TARGET = {
    "test_paths": ["tests/test_*.py"],
    "test_cwd": ".",
    "test_command": [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "tests", "-p", "{name}"],
}
TEST = """import pathlib, unittest
VALUE = int(pathlib.Path("value").read_text())
class T(unittest.TestCase):
    def test_control(self): self.assertGreaterEqual(VALUE, 0)
    def test_right(self): self.assertEqual(VALUE, 2)
"""


class Plan(unittest.TestCase):
    def test_the_reviewer_gets_the_message_and_not_the_answer(self) -> None:
        self.assertEqual(len(PLAN["cases"]), 13)
        for case in PLAN["cases"]:
            task = experiment.case_task("009", case["case"])
            for later in case["later"]:
                self.assertNotIn(later["commit"][:8], task)
                self.assertNotIn(later["problem"], task)
            self.assertNotIn("Claude-Session", task)

    def test_a_round_can_name_its_cases(self) -> None:
        self.assertEqual(len(history_experiment.matrix(PLAN)), 13)
        self.assertEqual([row["case"] for row in history_experiment.matrix(PLAN, "rest")], [1, 2])

    def test_every_review_fits_under_the_stop(self) -> None:
        self.assertTrue(experiment.has_room(PLAN, "first", [f"cost-{n}-1.0000" for n in range(1, 13)]))
        self.assertFalse(experiment.has_room(PLAN, "first", [f"cost-{n}-1.0000" for n in range(1, 14)]))


class Grade(unittest.TestCase):
    def test_the_later_repair_turns_the_test(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo, commits = Path(tmp), []

            def git(*args: str) -> str:
                who = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
                return subprocess.run(
                    ["git", *who, *args], cwd=repo, check=True, capture_output=True, text=True
                ).stdout.strip()

            git("init", "-q")
            (repo / "tests").mkdir()
            (repo / "tests/keep").write_text("", "utf-8")
            for value in (0, 1, 2):
                (repo / "value").write_text(str(value), "utf-8")
                git("add", ".")
                git("commit", "-qm", str(value))
                commits.append(git("rev-parse", "HEAD"))
            later = [{"commit": commits[2], "problem": "it is 1"}]
            plan = {"target": "t", "cases": [{"case": 1, "before": commits[0], "fix": commits[1], "later": later}]}
            blocking = {"severity": "blocking", "test": TEST}
            found = {"verdict": "reject", "cost_usd": 0.5, "findings": [blocking, {"severity": "note", "test": ""}]}
            with mock.patch.object(history_experiment, "load_target", return_value=TARGET):
                row = history_experiment.grade(plan, 1, repo, commits[2], json.loads(json.dumps(found)))
        self.assertEqual(row["findings"][0]["same_as"], [commits[2][:8]])
        self.assertEqual(row["findings"][1]["runs"], {})
        self.assertIn(
            "| 1 | reject | $0.50 | 1 | 1 | 1 of 1 | 1 of 1 | 1 | it is 1 |", history_experiment.table(plan, [row])
        )


if __name__ == "__main__":
    unittest.main()
