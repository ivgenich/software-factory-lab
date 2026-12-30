"""A verdict counts only for the patch it is about: "Re-run failed jobs" can put files of two attempts side by side."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import test_factory  # noqa: E402
from test_factory import NEW, TEST, Repo  # noqa: E402
from test_outcome import APPROVED, DONE, PASSED  # noqa: E402

from factory import collect, common, notes, publish, review, setup_target, verify  # noqa: E402

OTHER = {"patch_sha256": "0" * 64}


class Mixed(Repo):
    P = test_factory.Publish  # not by its name in this module, or its tests would run here again
    go, after_review, RUN, APPROVALS, GOOD = P.go, P.after_review, P.RUN, P.APPROVALS, P.GOOD
    REJECTED, base, ask = P.REJECTED, "", ()
    APPROVED, DONE, OK = APPROVED, DONE, PASSED
    stale: tuple = ()

    def before_publish(self, run: Path) -> None:
        for name, change in self.stale:
            file = run / name
            file.write_text(json.dumps(json.loads(file.read_text()) | change))

    def test_the_same_patch(self) -> None:
        self.assertIn("\noutcome: CHECKS_PASSED", self.go(DONE, PASSED, self.GOOD))

    def test_the_checks_of_another_patch(self) -> None:
        self.stale = (("verify.json", OTHER),)
        out = self.go(DONE, PASSED, self.GOOD)
        self.assertIn("action: stop", out)
        self.assertIn("NOT_FINISHED (verify_job)", out)

    def test_the_approval_of_another_patch(self) -> None:
        for change in (OTHER, {"patch_sha256": None}):
            with self.subTest(change):
                self.stale = (("review.json", change),)
                out = self.go(DONE, PASSED, self.GOOD)
                self.assertNotIn("action: pr", out)
                self.assertIn("REVIEW_FAILED", out)

    def test_a_repair_of_another_patch_or_checked_with_another(self) -> None:
        self.assertIn("# repaired", self.after_review(True))
        for name, change in (("cost.json", {"repairs": "0" * 64}), ("verify.json", OTHER)):
            with self.subTest(name):
                self.setUp()
                self.stale = ((f"repair/{name}", change),)
                self.assertNotIn("# repaired", self.after_review(True))

    def test_notes_about_another_patch_are_left_out(self) -> None:
        run = self.tmp / "run"
        run.mkdir()
        note = {"visible": True, "note": "Adding adds.", "reason": "r"}
        (run / "release-note.json").write_text(json.dumps(note))
        lesson = {"kind": "test", "lesson": "Test it.", "finding": "f", "missed": "m"}
        (run / "lessons.json").write_text(json.dumps({"answered": True, "summary": "s", "lessons": [lesson]}))
        page, seen = self.tmp / "page.md", self.tmp / "outputs"
        for stale, there in (((), True), ((("release-note.json", OTHER), ("lessons.json", OTHER)), False)):
            self.stale = stale
            seen.write_text("")
            with mock.patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": str(page), "GITHUB_OUTPUT": str(seen)}):
                out = self.go(DONE, PASSED, self.GOOD)
            self.assertEqual("Adding adds." in out, there)
            self.assertEqual("lessons_digest=\n" not in seen.read_text(), there)


class Written(Repo):
    """Each script writes which patch it judged."""

    def main(self, module: object, *args: object) -> None:
        with mock.patch.object(sys, "argv", ["x", *map(str, args)]), contextlib.redirect_stdout(io.StringIO()):
            module.main()  # type: ignore[attr-defined]

    def test_each_script(self) -> None:
        run, answer, out = self.tmp / "run", self.tmp / "answer.json", self.tmp / "out.json"
        run.mkdir()
        patch = run / "change.patch"
        self.patch({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST}).rename(patch)
        seen = common.sha256(patch)
        answer.write_text("{}")
        self.main(review, "read", "--answer", answer, "--patch", patch, "--out", out)
        self.assertEqual(publish.read(out)["patch_sha256"], seen)
        for step in ("read-release-note", "read-lessons"):
            self.main(notes, step, "--answer", answer, "--run", run, "--out", out)
            self.assertEqual(publish.read(out)["patch_sha256"], seen)
        with (
            mock.patch.object(verify, "load_target", return_value=self.target),
            mock.patch.object(verify, "check_jail"),
            mock.patch.object(verify, "whole_suite", return_value={"state": "off"}),
        ):
            self.main(verify, "--target", "t", "--patch", patch, "--repo", self.repo, "--out", out)
        self.assertEqual(publish.read(out)["patch_sha256"], seen)
        args = ("--repo", self.repo, "--git-dir", self.repo / ".git", "--answer", answer, "--out", self.tmp / "o")
        self.main(collect, *args, "--of", patch)
        self.assertEqual(publish.read(self.tmp / "o/cost.json")["repairs"], seen)


class Small(Repo):
    def test_a_file_is_written_whole_or_not_at_all(self) -> None:
        file = self.tmp / "x.json"
        common.write_json(file, {"a": 1})
        common.write_json(file, {"a": "\ud800"})  # half a character, which a test can print
        self.assertIn("ud800", file.read_text("utf-8"))
        with self.assertRaises(TypeError):
            common.write_json(file, {"a": object()})
        self.assertIn("a", json.loads(file.read_text("utf-8")))

    def test_a_command_that_prints_without_end_is_stopped(self) -> None:
        with mock.patch.object(verify, "MAX_OUTPUT", 1000):
            passed, said = verify.run(["yes"], self.repo, 30)
            self.assertEqual((passed, said), (False, "stopped after it printed 1000 bytes"))
            self.assertEqual(verify.run(["echo", "a"], self.repo, 30), (True, "a\n"))
        # What a command leaves running does not hold up the script, with or without the jail.
        start = time.monotonic()
        self.assertEqual(verify.run(["sh", "-c", "sleep 20 & echo a"], self.repo, 30), (True, "a\n"))
        self.assertFalse(verify.run(["sh", "-c", "sleep 20 & wait"], self.repo, 1)[0])
        self.assertLess(time.monotonic() - start, 10)
        self.assertIn("stopped after 1 seconds", verify.run(["sleep", "9"], self.repo, 1)[1])

    def test_a_script_that_is_called_ci_needs_no_lockfile(self) -> None:
        for command in ("npm run ci", "npm --prefix=web ci", "npm ci --workspace=web"):
            self.assertEqual(setup_target.lost_file(command.split(), self.repo), "", command)
        self.assertEqual(setup_target.lost_file(["npm", "ci"], self.repo), "package-lock.json")


if __name__ == "__main__":
    unittest.main()
