"""The plan of experiment 14: lessons only from the past, and the money. No network and no AI."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import test_factory  # noqa: E402

from factory import experiment, history_experiment, lessons_experiment  # noqa: E402

PLAN = experiment.load("014")
APPROVED_USD = 15
APPROVED_LATER_USD = 12  # for the round "without", on 1 January 2027


def lesson(text: str) -> dict:
    return {"kind": "rule", "lesson": text, "finding": "f", "missed": "m"}


class Plan(unittest.TestCase):
    def test_the_cases_are_those_of_experiment_12(self) -> None:
        old = experiment.load("012")
        for case in PLAN["cases"]:
            before = experiment.find(old, case["case"])
            for key in ("before", "fix", "python"):
                self.assertEqual(case[key], before[key])
            self.assertEqual([r["commit"] for r in case["later"]], [r["commit"] for r in before["later"]])
        self.assertEqual(len(PLAN["cases"]), 19)

    def test_every_reviewed_change_can_have_lessons_and_none_from_its_future(self) -> None:
        rows = [row | {"lessons": [lesson(row["commit"])]} for row in lessons_experiment.events(PLAN)]
        wanted = [row["case"] for row in history_experiment.matrix(PLAN)]
        self.assertEqual(sorted(wanted), [n for n in range(1, 20) if n != 13])
        for number in wanted:
            case = experiment.find(PLAN, number)
            text = lessons_experiment.known(rows, case["at"])
            self.assertIn("\n- ", text)
            for row in rows:
                self.assertEqual(row["commit"] in text, row["at"] < case["at"])
            for later in case["later"]:
                self.assertNotIn(later["commit"], text)
        self.assertEqual(lessons_experiment.known(rows, experiment.find(PLAN, 13)["at"]), "")

    def test_the_rounds_stay_under_what_the_owner_approved(self) -> None:
        stops = {name: row["stop_usd"] for name, row in PLAN["rounds"].items()}
        self.assertLessEqual(stops.pop("without"), APPROVED_LATER_USD)
        self.assertLessEqual(sum(stops.values()), APPROVED_USD)

    def test_the_round_without_lessons_differs_only_in_the_lessons(self) -> None:
        given, without = (history_experiment.matrix(PLAN, name) for name in ("first", "without"))
        self.assertEqual({row["arm"] for row in given}, {"lessons"})
        self.assertEqual({row["arm"] for row in without}, {"without"})
        self.assertEqual([row | {"arm": ""} for row in given], [row | {"arm": ""} for row in without])
        self.assertEqual(PLAN["rounds"]["first"]["parallel"], PLAN["rounds"]["without"]["parallel"])
        self.assertFalse((lessons_experiment.ROOT / "targets/coach-mcp-for-garmin.lessons.md").exists())


class Write(test_factory.Repo):
    def test_each_agent_gets_the_lessons_before_it_and_the_stop_holds(self) -> None:
        def commit(text: str, message: str) -> str:
            (self.repo / "ext/calc.py").write_text(text)
            test_factory.sh(self.repo, "add", "-A")
            test_factory.sh(self.repo, "commit", "-qm", message)
            done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True)
            return done.stdout.strip()

        before, fix = commit("a = 1\n", "start"), commit("a = 2\n", "the change")
        late = commit("a = 3\n", "Repair: a was two")
        case = {"case": 1, "before": before, "fix": fix, "at": 100}
        case["later"] = [{"commit": late, "at": n} for n in (10, 20, 30, 200)]
        limit = {"cap_usd": 0.25, "stop_usd": 0.6}
        plan = {"target": "t", "rounds": {"lessons": limit}, "cases": [case]}
        given, tasks = [], []

        def ask(target: str, tmp: Path, most: float) -> dict:
            tasks.append((tmp / "task.md").read_text())
            self.assertEqual((tmp / "repo/ext/calc.py").read_text(), "a = 2\n")
            return {"cost_usd": 0.2, "ended": "success", "summary": "", "lessons": [lesson(f"Rule {len(tasks)}.")]}

        out = self.tmp / "lessons.json"
        with (
            mock.patch.object(experiment, "load", return_value=plan),
            mock.patch.object(experiment, "case_task", return_value="Solve.\nthe issue"),
            mock.patch.object(lessons_experiment, "ask", ask),
            mock.patch.object(lessons_experiment, "put", lambda _, text: given.append(text)),
            mock.patch("builtins.print"),
        ):
            lessons_experiment.write("014", self.repo, out)
        self.assertEqual(len(json.loads(out.read_text())), 2)  # a third could pass the stop of $0.60
        self.assertEqual(given[0], "")
        self.assertIn("- Rule 1.\n", given[1])
        self.assertIn("> Repair: a was two", tasks[0])
        self.assertIn("+a = 2", tasks[0])


if __name__ == "__main__":
    unittest.main()
