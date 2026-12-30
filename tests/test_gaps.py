"""What the reviewer is told about the change's own tests. No AI, no network."""

from __future__ import annotations

import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_factory import NEW, OLD, TEST, Repo, sh  # noqa: E402
from test_mutate import LIMIT, WEAK  # noqa: E402
from test_targets import FLOWS  # noqa: E402

from factory import gaps, gate, verify  # noqa: E402

TASK = "Review the staged change.\n\nTitle: fits is wrong\n"


class Gaps(Repo):
    def main(self, files: dict[str, str | None]) -> str:
        """The task after the step, for a change that is staged as review.py leaves it."""
        gate.apply_patch(self.patch(files), self.repo)
        task = self.tmp / "task.md"
        task.write_text(TASK)
        with (
            mock.patch.object(gaps, "load_target", return_value=self.target),
            mock.patch.object(sys, "argv", ["x", "--target", "x", "--repo", str(self.repo), "--task", str(task)]),
            mock.patch.dict("os.environ", {"FACTORY_JAIL": "0"}),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            gaps.main()
        return task.read_text()

    def test_the_reviewer_gets_what_no_test_notices(self) -> None:
        task = self.main({"ext/calc.py": LIMIT, "ext/tests/test_calc.py": WEAK})
        self.assertIn("- `ext/calc.py:3`: `if a <= b:` became `if (a < b):`", task)
        self.assertLess(task.index("became"), task.index("Title: fits is wrong"))
        self.assertTrue(task.startswith("Review the staged change.\n"))
        self.assertEqual((self.repo / "ext/calc.py").read_text(), LIMIT)

    def test_a_test_that_failed_before_does_not_hide_the_gap(self) -> None:
        more = WEAK + "\n    def test_old(self):\n        self.fails()\n"
        self.assertIn("became `if (a < b):`", self.main({"ext/calc.py": LIMIT, "ext/tests/test_calc.py": more}))

    def test_nothing_is_said_without_a_gap_or_a_measurement(self) -> None:
        endless = WEAK.replace("self.assertEqual", "__import__('time').sleep(9); self.assertEqual")
        for name, files in {
            "strong tests": {"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST},
            "tests that do not load": {"ext/calc.py": LIMIT, "ext/tests/test_calc.py": TEST},
            "tests that are slow": {"ext/calc.py": LIMIT, "ext/tests/test_calc.py": endless},
            "no Python": {"ext/a.js": "let a = 1 + 1\n", "ext/tests/test_calc.py": TEST},
            "no test": {"ext/calc.py": NEW},
        }.items():
            with self.subTest(name), mock.patch.object(gaps, "SLOWEST", 2.0):
                self.assertEqual(self.main(files), TASK)
            sh(self.repo, "reset", "-q", "--hard")

    def test_its_own_failure_does_not_stop_the_review(self) -> None:
        with mock.patch.object(verify, "run_modules", side_effect=RuntimeError("no")):
            self.assertEqual(self.main({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST}), TASK)

    def test_a_broken_line_never_reaches_the_reviewer(self) -> None:
        def leaves(repo: Path, *_: object, **__: object) -> None:
            (repo / "ext/calc.py").write_text(OLD)
            raise RuntimeError("no")

        with mock.patch.object(gaps.mutate, "strength", leaves), self.assertRaisesRegex(SystemExit, "was left"):
            self.main({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST})

    def test_the_step_is_jailed_and_comes_before_the_key(self) -> None:
        text = (FLOWS / "agent.yml").read_text("utf-8")
        step = text[text.index("- name: What the change's own tests do not notice") : text.index("- name: The agent\n")]
        self.assertIn("if: ${{ inputs.role == 'reviewer' }}", step)
        self.assertIn('FACTORY_JAIL: "1"', step)
        self.assertNotIn("secrets", step)
        self.assertLess(text.index("- name: Its task"), text.index(step))


if __name__ == "__main__":
    unittest.main()
