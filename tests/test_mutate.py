"""The breaks: which ones are made, and what the proof says about them. No AI, no network."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_factory import NEW, TEST, Repo  # noqa: E402

from factory import mutate, report, strength_experiment  # noqa: E402

LIMIT = "def fits(a, b):\n    # é\n    if a <= b:\n        return 'yes'\n    return 'no'\n"
WEAK = "import sys, unittest\nsys.path.insert(0, '.')\nfrom calc import fits\n\n\nclass T(unittest.TestCase):\n    def test_fits(self):\n        self.assertEqual((fits(1, 2), fits(3, 2)), ('yes', 'no'))\n"  # noqa: E501


def made(source: str, lines: set[int] | None = None) -> list[tuple[int, str, str]]:
    rows = mutate.breaks(source, lines or set(range(1, 99)))
    return [(r["line"], r["was"], r["now"]) for r in rows]


class Breaks(unittest.TestCase):
    def test_an_edge_gets_both_its_breaks_and_a_plain_comparison_one(self):
        self.assertEqual([r[2] for r in made("if a < b:\n    x = c\n")], ["if (not (a < b)):", "if (a <= b):"])
        self.assertEqual([r[2] for r in made("if a == b:\n    x = c\n")], ["if (a != b):"])

    def test_only_the_asked_lines(self):
        self.assertEqual(made("x = a + b\ny = a - b\n", {2}), [(2, "y = a - b", "y = (a + b)")])

    def test_a_condition_added_on_its_own_line_counts(self):
        rows = made("x = (a\n     and b)\n", {2})
        self.assertEqual([(line, now) for line, _, now in rows], [(2, "x = ((a or b))")])

    def test_text_before_the_break_may_hold_wide_letters(self):
        self.assertEqual(made("x = 'é…', a + b\n"), [(1, "x = 'é…', a + b", "x = 'é…', (a - b)")])

    def test_nothing_for_logs_docs_annotations_and_plain_answers(self):
        source = 'def f(a: int = None) -> "list[1]":\n    """1 + 1"""\n    log.info("%d", 1 + 1)\n    return False\n'
        self.assertEqual([r[2] for r in made(source)], ["return True"])

    def test_every_break_is_python(self):
        source = Path(mutate.__file__).read_text("utf-8")
        rows = mutate.breaks(source, set(range(1, 999)))
        self.assertGreater(len(rows), 50)
        for row in rows:
            compile(row["source"], "x", "exec")

    def test_every_line_gets_one_before_any_gets_two(self):
        rows = [{"path": "a", "line": n} for n in (1, 1, 1, 2, 3)]
        self.assertEqual([r["line"] for r in mutate.pick(rows, 4)], [1, 2, 3, 1])


class Strength(Repo):
    def test_a_strong_proof_notices_every_break(self):
        got = self.verified({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST})
        self.assertTrue(got["ok"])
        self.assertEqual(got["strength"]["tried"], 2)
        self.assertEqual(got["strength"]["unnoticed"], [])

    def test_a_weak_proof_misses_the_edge_and_the_change_still_passes(self):
        got = self.verified({"ext/calc.py": LIMIT, "ext/tests/test_calc.py": WEAK})
        self.assertTrue(got["ok"])
        missed = {"path": "ext/calc.py", "line": 3, "was": "if a <= b:", "now": "if (a < b):"}
        self.assertEqual(got["strength"]["unnoticed"], [missed])
        self.assertEqual((self.repo / "ext/calc.py").read_text(), LIMIT)

    def test_its_own_failure_changes_nothing(self):
        with mock.patch.object(mutate, "strength", side_effect=RuntimeError("no")):
            got = self.verified({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST})
        self.assertTrue(got["ok"])
        self.assertEqual(got["strength"], {"error": "RuntimeError"})

    def test_it_stops_when_its_time_is_over(self):
        self.patch({"ext/calc.py": NEW})
        (self.repo / "ext/calc.py").write_text(NEW)
        self.git_add()
        times = iter([0, 1, mutate.MAX_SECONDS + 1, mutate.MAX_SECONDS + 1])
        got = mutate.strength(self.repo, ["ext/calc.py"], lambda: 0, lambda: next(times))
        self.assertEqual((got["possible"], got["tried"]), (2, 1))

    def git_add(self) -> None:
        mutate.git("add", "-A", cwd=self.repo)


class Words(unittest.TestCase):
    def test_the_pull_request_names_what_was_missed(self):
        row = {"path": "ext/a.py", "line": 3, "was": "a | `b`", "now": "<img src=x> @bob"}
        text = "\n".join(report.strength({"possible": 9, "tried": 2, "unnoticed": [row]}))
        self.assertIn("2 small ways, one at a time (of 9 possible ones)", text)
        self.assertIn("| `ext/a.py:3` | `a \\| 'b'` | `<img src=x> @bob` |", text)

    def test_no_result_is_not_called_strong(self):
        self.assertIn("Not measured", report.strength({"error": "X"})[0])
        self.assertIn("Not measured", report.strength({})[0])
        self.assertIn("says nothing", report.strength({"possible": 0, "tried": 0, "unnoticed": []})[0])

    def test_the_experiment_has_every_change_once(self):
        rows = strength_experiment.matrix(strength_experiment.experiment.load("007"))
        self.assertEqual(len({(r["case"], r["kind"]) for r in rows}), 23)


if __name__ == "__main__":
    unittest.main()
