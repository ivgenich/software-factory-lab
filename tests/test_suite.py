"""The target's whole suite on both sides: it names what broke and never changes the verdict. No AI, no network."""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_factory import NEW, TEST, Repo, sh  # noqa: E402
from test_targets import FLOWS, JAIL  # noqa: E402

from factory import report, verify  # noqa: E402

GOOD = {"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST}
LESS = TEST.replace("add(1, 2), 3", "add(1, 2), -1").replace("test_add", "test_less")  # right on the old code only
ALWAYS = TEST.replace("add(1, 2), 3", "1, 2").replace("test_add", "test_always")
SLOW = "import time\n" + TEST.replace("self.assertEqual(add(1, 2), 3)", "time.sleep(60)")


class Suite(Repo):
    def changed(self, others: dict[str, str], change: dict[str, str] | None = None) -> dict:
        """The verdict on a change to a target that has these other test modules."""
        for name, text in others.items():
            (self.repo / f"ext/tests/test_{name}.py").write_text(text)
        sh(self.repo, "add", ".")
        sh(self.repo, "commit", "-qm", "more tests", "--allow-empty")
        return self.verified(change or GOOD)

    def suites(self, seconds: float = 60) -> dict:
        with contextlib.redirect_stdout(io.StringIO()):
            return verify.both_suites(self.repo, self.target, seconds)

    def test_a_failure_from_before_and_a_new_one_are_told_apart(self) -> None:
        self.assertTrue(self.changed({"less": LESS, "always": ALWAYS})["ok"])
        found = self.suites()
        self.assertEqual(found["state"], "compared")
        self.assertEqual(found["fails_now"], ["ext/tests/test_less.py: T.test_less"])
        self.assertEqual(found["failed_already"], ["ext/tests/test_always.py: T.test_always"])
        self.assertEqual(
            found["old_code"], {"modules": 3, "finished": 3, "passed": 1, "failed": 1, "skipped": 0}
        )  # test_old.py has no test
        self.assertEqual(found["new_code"], {"modules": 4, "finished": 4, "passed": 1, "failed": 2, "skipped": 0})
        self.assertEqual((self.repo / "ext/calc.py").read_text(), NEW)
        text = "\n".join(report.suite(found))
        self.assertIn("FAILS NOW AND DID NOT BEFORE: `ext/tests/test_less.py: T.test_less`.", text)
        self.assertIn("Failed before too: `ext/tests/test_always.py: T.test_always`.", text)
        for verdict, times in (({"suite": found}, 1), ({}, 0)):  # a file from before this existed has none
            review = {"verdict": "approve", "findings": []}
            body = report.pr_body({}, {"proof": [], "checks": []} | verdict, {}, 7, "u", review, False, {}, {})
            self.assertEqual(body.count("## The target's whole test suite"), times)

    def test_the_verdict_is_written_first_and_stays(self) -> None:
        self.changed({"less": LESS})
        sh(self.repo, "reset", "-q", "--hard")
        out, written = self.tmp / "verify.json", []
        argv = ["x", "--target", "coach-mcp-for-garmin", "--patch", str(self.patch(GOOD))]

        def suite(*args: object) -> dict:
            written.append(json.loads(out.read_text()))
            return both(*args)

        both = verify.whole_suite
        with (
            mock.patch.object(sys, "argv", [*argv, "--repo", str(self.repo), "--out", str(out)]),
            mock.patch.dict("os.environ", {"FACTORY_JAIL": "0", "GITHUB_OUTPUT": ""}),
            mock.patch.object(verify, "load_target", return_value=self.target),
            mock.patch.object(verify, "whole_suite", suite),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            verify.main()
        got = json.loads(out.read_text())
        self.assertEqual(got.pop("suite")["fails_now"], ["ext/tests/test_less.py: T.test_less"])
        self.assertEqual(written[0].pop("suite")["state"], "not_run")
        self.assertEqual((got["ok"], [got]), (True, written))

    def test_a_module_that_does_not_load_any_more(self) -> None:
        change = GOOD | {"ext/calc.py": NEW + "\n\ndef newer():\n    pass\n"}
        self.changed({"old": "from calc import OLDER\n"}, change)
        self.assertEqual(self.suites()["failed_already"], ["ext/tests/test_old.py: could not be loaded or set up"])
        sh(self.repo, "reset", "-q", "--hard")
        self.changed({"old": "import calc\nassert not hasattr(calc, 'newer')\n"}, change)
        self.assertEqual(self.suites()["fails_now"], ["ext/tests/test_old.py: could not be loaded or set up"])

    def test_a_module_that_does_not_end(self) -> None:
        self.changed({"slow": SLOW, "less": LESS})
        with mock.patch.object(verify.os, "cpu_count", return_value=4):
            found = self.suites(4)
        self.assertEqual((found["state"], found["not_compared"]), ("partly", ["ext/tests/test_slow.py"]))
        self.assertEqual(found["fails_now"], ["ext/tests/test_less.py: T.test_less"])
        self.assertIn("NOT COMPARED, for the limit of 4 seconds", "\n".join(report.suite(found)))

    def test_when_nothing_ends_or_can_be_read(self) -> None:
        self.changed({"old": SLOW})
        self.target["test_command"] = ["sh", "-c", "exec sleep 30", "{name}"]
        self.assertEqual(self.suites(0.3)["state"], "timed_out")
        self.target["test_command"] = ["false", "{name}"]
        found = self.suites()
        self.assertEqual(found["state"], "unreadable")
        self.assertIn("No comparison: no result of the original code", "\n".join(report.suite(found)))

    def test_what_fails_only_once_is_unstable(self) -> None:
        turn = self.tmp / "turn"
        turn.write_text("")
        coin = f"        import pathlib\n        turn = pathlib.Path({str(turn)!r})\n"
        coin += "        turn.write_text(turn.read_text() + 'x')\n        self.assertNotEqual(turn.read_text(), 'xx')\n"
        self.changed({"coin": TEST.replace("        self.assertEqual(add(1, 2), 3)\n", coin)})
        found = self.suites()
        self.assertEqual((found["fails_now"], found["unstable"]), ([], ["ext/tests/test_coin.py: T.test_add"]))

    def test_no_run_has_a_reason(self) -> None:
        self.changed({})
        for more, ok, left, why in (
            ({"suite_minutes": 0}, True, 9999, "turn it off"),
            ({}, False, 9999, "did not pass"),
            ({}, True, 200, "no time"),
        ):
            with self.subTest(why):
                found = verify.whole_suite(self.repo, self.target | more, ok, left)
                self.assertEqual(found["state"], "not_run")
                self.assertIn(why, report.suite(found)[0])
        with mock.patch.object(verify, "run_suite", side_effect=OSError("full")):
            self.assertIn("OSError", self.suites()["reason"])

    def test_the_suite_ends_before_the_job_is_stopped(self) -> None:
        minutes = re.search(r"timeout-minutes: (\d+)", (FLOWS / "verify.yml").read_text())
        self.assertGreaterEqual(int(minutes[1]) * 60 - verify.SUITE_END, 15 * 60)  # the set-up comes before it
        with mock.patch.object(verify, "both_suites", side_effect=lambda r, t, seconds: seconds):
            self.assertEqual(verify.whole_suite(self.repo, self.target, True, 9999), 600)
            self.assertEqual(verify.whole_suite(self.repo, self.target, True, 720), 300)

    @unittest.skipUnless(JAIL, "bubblewrap does not run here")
    def test_the_same_inside_the_jail(self) -> None:
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}):
            self.changed({"less": LESS, "slow": SLOW})
            with mock.patch.object(verify.os, "cpu_count", return_value=4):
                found = self.suites(6)
        self.assertEqual(found["fails_now"], ["ext/tests/test_less.py: T.test_less"])
        self.assertEqual(found["not_compared"], ["ext/tests/test_slow.py"])
        self.assertEqual(sh(self.repo, "diff"), "")


if __name__ == "__main__":
    unittest.main()
