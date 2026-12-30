"""Tests of the release note and the lessons. No network and no AI."""

from __future__ import annotations

import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_factory  # noqa: E402

from factory import lessons, notes, publish, report  # noqa: E402

ISSUE = "Solve this issue.\n# Adding\nadd(1, 2) gives -1\n"
FOUND = {"verdict": "reject", "findings": [
    {"severity": "blocking", "place": "calc.py:2", "problem": "floats", "evidence": "ran it"},
    {"severity": "note", "place": "calc.py:1", "problem": "a small thing", "evidence": ""},
]}  # fmt: skip
LESSON = {"kind": "test", "lesson": "When adding, test floats.", "finding": "f", "missed": "m"}


def answer(form: dict | None, **more: object) -> dict:
    return {"is_error": False, "subtype": "success", "total_cost_usd": 0.1, "structured_output": form} | more


class Tasks(test_factory.Repo):
    def setUp(self) -> None:
        super().setUp()
        self.run_dir = self.tmp / "run"
        (self.run_dir / "repair").mkdir(parents=True)
        self.patch({"ext/calc.py": test_factory.NEW}).rename(self.run_dir / "change.patch")
        self.patch({"ext/calc.py": test_factory.NEW + "# repaired\n"}).rename(self.run_dir / "repair/change.patch")
        (self.run_dir / "review.json").write_text(json.dumps(FOUND))
        (self.run_dir / "repair/result.json").write_text(json.dumps({"status": "done", "assumptions": ["kept ints"]}))
        (self.run_dir / "repair/cost.json").write_text(json.dumps({"cost_usd": 1.0}))

    def repair_passed(self, ok: bool) -> None:
        (self.run_dir / "repair/verify.json").write_text(json.dumps({"ok": ok}))
        test_factory.bound(self.run_dir)

    def test_the_note_is_about_the_change_that_is_published(self) -> None:
        for ok in (True, False):
            with self.subTest(ok):
                self.repair_passed(ok)
                task = notes.release_note_task(self.run_dir, self.repo, ISSUE, "Hebrew")
                self.assertEqual("# repaired" in task, ok)
                self.assertEqual("# repaired" in (self.repo / "ext/calc.py").read_text(), ok)
                self.assertIn("in Hebrew", task)
                self.assertNotIn("Solve this issue", task)
                test_factory.sh(self.repo, "reset", "-q", "--hard")

    def test_the_lessons_get_the_blocking_findings_and_both_changes(self) -> None:
        self.repair_passed(True)
        task = notes.lessons_task(self.run_dir, self.repo, ISSUE)
        for part in ("floats", "ran it", "kept ints", "# repaired", "add(1, 2) gives -1"):
            self.assertIn(part, task)
        self.assertNotIn("a small thing", task)

    def test_the_lessons_hear_that_the_repair_failed(self) -> None:
        self.repair_passed(False)
        task = notes.lessons_task(self.run_dir, self.repo, ISSUE)
        self.assertIn("did not pass", task)
        self.assertNotIn("# repaired", task)


class Answers(unittest.TestCase):
    def test_a_note(self) -> None:
        form = {"visible": True, "note": "Better.", "reason": "r"}
        self.assertEqual(notes.read_release_note(answer(form))["note"], "Better.")
        self.assertEqual(notes.read_release_note(answer(form | {"visible": False}))["note"], "")

    def test_no_answer(self) -> None:
        empty = {"visible": True, "note": " ", "reason": "r"}
        for said in (
            {},
            answer(None),
            answer({"visible": True, "note": "x", "reason": ""}, is_error=True),
            answer(empty),
        ):
            self.assertIsNone(notes.read_release_note(said)["visible"])
        self.assertFalse(notes.read_lessons({})["answered"])

    def test_at_most_three_lessons_and_none_cut(self) -> None:
        rows = [LESSON | {"lesson": "x" * 301}, LESSON | {"lesson": " "}, *[LESSON] * 4]
        self.assertEqual(notes.read_lessons(answer({"summary": "s", "lessons": rows}))["lessons"], [LESSON] * 3)


class Words(unittest.TestCase):
    def test_the_note_in_the_pull_request(self) -> None:
        self.assertIn("&lt;b>hi", report.release_note({"visible": True, "note": "<b>hi", "reason": "r"})[0])
        self.assertIn("will not notice", report.release_note({"visible": False, "note": "", "reason": "r"})[0])
        self.assertIn("No answer", report.release_note({})[0])

    def test_lessons_in_the_pull_request_only_after_a_reject(self) -> None:
        verify = {"proof": [], "checks": []}
        learned = {"answered": True, "summary": "s", "lessons": [LESSON]}
        for verdict in ("reject", "approve"):
            review = {"verdict": verdict, "findings": []}
            text = report.pr_body({}, verify, {}, 7, "u", review, False, {}, learned)
            self.assertEqual("When adding, test floats." in text, verdict == "reject")


class Propose(unittest.TestCase):
    def api(self, old: str | None, pulls: object) -> tuple[mock.Mock, list]:
        calls = []

        def call(method, path, body=None):
            calls.append((method, path, body))
            if path.startswith("git/ref/"):
                return {"object": {"sha": "abc"}}
            if path.startswith("contents/targets?"):
                return [] if old is None else [{"path": "targets/t.lessons.md", "sha": "blob"}]
            if method == "GET":
                return {"content": base64.b64encode(old.encode()).decode()}
            if path == "pulls":
                if isinstance(pulls, Exception):
                    raise pulls
                return pulls
            return {}

        return mock.Mock(call=call, repo="me/lab"), calls

    def go(self, old: str | None, pulls: object, text: str = "When adding,\ntest floats.") -> tuple[str, str, list]:
        api, calls = self.api(old, pulls)
        found = {"answered": True, "summary": "s", "lessons": [LESSON | {"lesson": text}]}
        where = lessons.propose(api, "t", found, "7", "99", "u")
        put = next(body for method, _, body in calls if method == "PUT")
        return where, base64.b64decode(put["content"]).decode(), calls

    def test_the_first_lesson_makes_the_file(self) -> None:
        where, text, calls = self.go(None, {"html_url": "https://pr"})
        self.assertEqual(where, "https://pr")
        self.assertEqual(text, lessons.HEADER + "- When adding, test floats.\n")
        self.assertTrue(calls[-1][2]["draft"])

    def test_a_later_one_goes_below_the_old_ones(self) -> None:
        _, text, calls = self.go(lessons.HEADER + "- Old.", {"html_url": "x"})
        self.assertTrue(text.endswith("- Old.\n- When adding, test floats.\n"))
        self.assertEqual(next(b for m, _, b in calls if m == "PUT")["sha"], "blob")

    def test_nothing_is_written_to_main(self) -> None:
        _, _, calls = self.go(None, {"html_url": "x"})
        self.assertEqual(calls[2][2]["ref"], "refs/heads/lessons/issue-7-run-99")
        self.assertEqual(calls[3][2]["branch"], "lessons/issue-7-run-99")
        self.assertEqual({m for m, _, _ in calls}, {"GET", "POST", "PUT"})

    def test_when_actions_may_not_open_pull_requests(self) -> None:
        self.assertIn("/compare/main...lessons/issue-7", self.go(None, RuntimeError("GitHub answered 403 to POST"))[0])
        with self.assertRaises(RuntimeError):
            self.go(None, RuntimeError("GitHub answered 500 to POST"))

    def test_other_lessons_than_the_preview_showed_are_refused(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "lessons.json"
            file.write_text("{}")
            for seen in ("", "0" * 64):
                argv = ["x", "--target", "coach-mcp-for-garmin", "--file", str(file), "--expect", seen]
                more = ["--run-url", "u", "--run-id", "1", "--issue", "7"]
                with mock.patch.object(sys, "argv", argv + more), self.assertRaisesRegex(SystemExit, "Not proposed"):
                    lessons.main()


class Digest(unittest.TestCase):
    def test_the_owner_approves_the_note_and_the_lessons_too(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            seen = {publish.digest(Path(folder))}
            for name in ("release-note.json", "lessons.json"):
                (Path(folder) / name).write_text("{}")
                seen.add(publish.digest(Path(folder)))
            self.assertEqual(len(seen), 3)


if __name__ == "__main__":
    unittest.main()
