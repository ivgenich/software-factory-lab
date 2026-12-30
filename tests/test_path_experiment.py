import json
import tempfile
import unittest
from pathlib import Path

import test_factory as base

from factory import experiment, path_experiment

PLAN = experiment.load("010")


class Cases(unittest.TestCase):
    def test_every_case_has_an_issue_and_a_hidden_test(self):
        folder = experiment.folder("010")
        for case in PLAN["cases"]:
            text = experiment.case_task("010", case["case"])
            self.assertNotIn(case["fix"][:7], text)
            for word in (".py", "ext/", "`", "test"):  # a user names no file, function or field
                self.assertNotIn(word, text.partition("\n")[2].lower().replace("latest", ""), case["case"])
            self.assertTrue((folder / "hidden" / f"{case['case']:02}.py").exists())
        self.assertEqual([c["case"] for c in PLAN["cases"]], list(range(1, 11)))

    def test_no_agent_may_spend_more_than_the_rounds_stop_counts_with(self):
        self.assertLessEqual(max(PLAN["shares"].values()), PLAN["cap_usd"])
        self.assertTrue(experiment.has_room(PLAN, "first", ["cost-coder-1-23.5"]))
        self.assertFalse(experiment.has_room(PLAN, "first", ["cost-coder-1-23.7"]))


class Row(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)

    def write(self, name, value):
        path = self.run_dir / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(value), "utf-8")

    def row(self):
        return path_experiment.row(1, self.run_dir)

    def coder(self, correct, ok=True, status="done"):
        self.write("coder/result.json", {"status": status})
        self.write("coder/cost.json", {"cost_usd": 1.0, "ended": "success"})
        self.write("coder-grade/grade.json", {"ok": ok, "correct": correct})

    def test_an_approved_change_is_opened_right_or_wrong(self):
        self.write("review/review.json", {"verdict": "approve", "cost_usd": 0.4, "findings": []})
        for correct, outcome in ((True, "right"), (False, "wrong")):
            self.coder(correct)
            self.assertEqual((self.row()["opened"], self.row()["outcome"]), ("coder", outcome))
        self.assertIn("| 1 | 0 | 1 | 0 | 0 | $1.40 |", path_experiment.table([self.row()]))

    def test_the_repair_is_opened_only_when_it_passed(self):
        self.coder(False)
        self.write("review/review.json", {"verdict": "reject", "cost_usd": 0.4, "findings": []})
        self.write("repair/result.json", {"status": "done"})
        self.write("repair-grade/grade.json", {"ok": True, "correct": True})
        self.assertEqual((self.row()["opened"], self.row()["outcome"]), ("repair", "right"))
        self.write("repair-grade/grade.json", {"ok": False, "correct": True})
        self.assertEqual((self.row()["opened"], self.row()["outcome"]), ("coder", "wrong"))

    def test_nothing_is_opened_without_a_review_or_a_passed_check(self):
        self.assertEqual(self.row()["outcome"], "none")
        self.coder(True)
        self.assertEqual(self.row()["outcome"], "none")
        self.write("review/review.json", {"verdict": "approve", "cost_usd": 0.4, "findings": []})
        for change in ({"ok": False}, {"status": "needs_info"}):
            self.coder(True, **change)
            self.assertEqual(self.row()["outcome"], "none")
        self.assertIn("| 1 |", path_experiment.table([self.row()]))


class Checked(base.Repo):
    def test_it_says_why_a_change_is_stopped(self):
        target = base.TARGET if hasattr(base, "TARGET") else path_experiment.load_target("coach-mcp-for-garmin")
        patch = self.patch({"ext/calc.py": base.NEW})
        base.sh(self.repo, "reset", "-q", "--hard")
        found = path_experiment.checked(self.repo, patch, target | {"checks": []})
        self.assertFalse(found["ok"])
        self.assertIn("no test module was added or changed", found["why"])
        self.assertEqual(found["files"], 1)


if __name__ == "__main__":
    unittest.main()
