"""Which changes run the cases of the old experiments in checks.yml."""

from __future__ import annotations

import contextlib
import io
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from factory import relevant  # noqa: E402

FLOW = (ROOT / ".github/workflows/checks.yml").read_text("utf-8")
CASES = FLOW[FLOW.index("\n  planned-case:") :]


class Relevant(unittest.TestCase):
    def go(self, *paths: str) -> bool:
        said = io.StringIO()
        with (
            mock.patch.object(sys, "stdin", io.StringIO("".join(f"{path}\n" for path in paths))),
            mock.patch.dict("os.environ", {"GITHUB_OUTPUT": ""}),
            contextlib.redirect_stdout(said),
        ):
            relevant.main()
        return "cases=yes" in said.getvalue()

    def test_what_runs_them(self) -> None:
        for path in (
            "factory/gate.py", "factory/common.py", "factory/mutate.py", "factory/setup_target.py",
            "factory/__init__.py",
            ".github/workflows/checks.yml", "experiments/001/cases.json", "experiments/002/wrong/01.patch",
            "experiments/006/issues/01.md", "targets/coach-mcp-for-garmin.json", "something/new.txt",
            "factory/data.json",
        ):  # fmt: skip
            with self.subTest(path):
                self.assertTrue(self.go("README.md", path))

    def test_what_does_not(self) -> None:
        for path in (
            "README.md", "docs/install.md", "docs/target-template.json", "tests/test_gate.py", "agent/run.sh",
            "experiments/001/README.md", "experiments/014/cases.json", "factory/watch.py", "factory/publish.py",
            ".github/workflows/line.yml", "targets/software-factory-demo.json", "LICENSE",
        ):  # fmt: skip
            with self.subTest(path):
                self.assertFalse(self.go(path))

    def test_an_empty_list_runs_them(self) -> None:
        self.assertTrue(self.go())

    def test_it_starts_from_what_the_workflow_runs(self) -> None:
        self.assertEqual(set(re.findall(r"-m factory\.(\w+)", CASES)), set(relevant.STARTS))
        named = set(re.findall(r"--experiment (\d+)|experiments/(\d+)/", CASES))
        self.assertEqual({a or b for a, b in named}, set(relevant.EXPERIMENTS))
        self.assertEqual(set(re.findall(r"--target (\S+)", CASES)), {relevant.TARGET})

    def test_every_step_of_a_case_asks_and_no_case_job_is_skipped_whole(self) -> None:
        steps = re.findall(r"^      - (.*)$", CASES, re.MULTILINE)
        self.assertEqual(set(steps), {"if: ${{ env.RUN_CASE == 'true' }}"})
        self.assertEqual(CASES.count("    if: ${{ !cancelled() && github.event_name == 'pull_request' }}\n"), 2)
        self.assertEqual(CASES.count("RUN_CASE: ${{ needs.changes.outputs.cases != 'no' }}"), 2)


if __name__ == "__main__":
    unittest.main()
