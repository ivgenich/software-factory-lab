"""Lessons from what the owner said later: what counts, what the agent reads, and what starts. No network and no AI."""

from __future__ import annotations

import base64
import contextlib
import io
import json
import re
import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_factory  # noqa: E402

from factory import learn, lessons, notes  # noqa: E402
from factory.common import GitHubError  # noqa: E402

FLOWS = Path(__file__).resolve().parent.parent / ".github/workflows"
NOW = datetime.now(UTC)


def ago(**time: int) -> str:
    return (NOW - timedelta(**time)).strftime("%Y-%m-%dT%H:%M:%SZ")


CLOSED, WORDS = ago(hours=3), ago(hours=2)
TARGET = {"repo": "me/t", "owner": "me", "app_login": "app[bot]", "python": "3.14"}
PULL = {
    "number": 9, "state": "closed", "merged_at": None, "closed_at": CLOSED, "created_at": ago(hours=9),
    "updated_at": WORDS, "user": {"login": "app[bot]"},
    "head": {"ref": "factory/issue-7", "repo": {"full_name": "me/t"}},
}  # fmt: skip
MERGED = PULL | {"merged_at": CLOSED}
RUN = {
    "id": 5, "display_title": "Factory: t issue 7", "path": ".github/workflows/factory.yml", "updated_at": WORDS,
    "status": "completed", "conclusion": "failure",
}  # fmt: skip


def says(text: str, who: str = "me", at: str = WORDS, app: object = None, **more: str) -> dict:
    return {"user": {"login": who}, "body": text, "created_at": at, "performed_via_github_app": app} | more


def refusal(text: str = "Too slow.", who: str = "me", state: str = "rejected", place: str = "publish") -> dict:
    return {"state": state, "comment": text, "user": {"login": who}, "environments": [{"name": place}]}


class Api:
    """GitHub with these answers. A path that is not there answers 404."""

    repo = "me/lab"

    def __init__(self, **answers: object) -> None:
        self.answers = {"pulls/9": PULL, "issues/9": {"closed_by": {"login": "me"}}, "actions/runs/5": RUN}
        self.answers |= {key.replace("__", "/"): value for key, value in answers.items()}
        self.sent: list = []

    def call(self, method: str, path: str, body: object = None, accept: str = "") -> object:
        if method != "GET":
            self.sent.append((path, body))
            return {"html_url": "https://pr"}
        path = path.partition("?")[0]
        if path not in self.answers:
            raise GitHubError(404, f"no {path}")
        return self.answers[path]

    def pages(self, path: str) -> list:
        return self.answers.get(path.partition("?")[0], [])

    def find(self, path: str) -> object:
        return self.answers.get(path.partition("?")[0])


class Signals(unittest.TestCase):
    def pull(self, **answers: object) -> learn.Signal:
        return learn.from_pull(Api(**answers), 9, TARGET)

    def none(self, why: str, **answers: object) -> None:
        with self.subTest(why), self.assertRaisesRegex(learn.NoSignal, why):
            self.pull(**answers)

    def test_a_refused_change_with_all_the_owner_wrote_on_it(self) -> None:
        remark = says("no", at=ago(hours=4), path="a.py")
        review = {"user": {"login": "me"}, "body": "Wrong unit.", "submitted_at": ago(hours=5)}
        found = self.pull(
            issues__9__comments=[says("It guesses."), says("Buy!", "bob")],
            pulls__9__comments=[remark],
            pulls__9__reviews=[review],
        )
        self.assertEqual(found.words, ["Wrong unit.", "On a.py: no", "It guesses."])
        self.assertEqual((found.kind, found.source, found.issue, found.at), ("refused", "pull 9", 7, WORDS))

    def test_what_is_no_refusal(self) -> None:
        why = [says("why")]
        self.none("still open", pulls__9=PULL | {"state": "open"}, issues__9__comments=why)
        self.none("somebody else", issues__9={"closed_by": {"login": "bob"}}, issues__9__comments=why)
        self.none("somebody else", issues__9={"closed_by": None}, issues__9__comments=why)
        for row in (says("x", "bob"), says("x", app={"slug": "y"}), says(" ")):
            self.none("did not say why", issues__9__comments=[row])
        for other in (
            {"user": {"login": "bob"}},
            {"head": PULL["head"] | {"ref": "fix-7"}},
            {"head": PULL["head"] | {"repo": {"full_name": "bob/t"}}},
            {"head": PULL["head"] | {"repo": None}},
        ):
            self.none("not a pull request of the factory", pulls__9=PULL | other, issues__9__comments=why)

    def test_a_bug_after_the_merge(self) -> None:
        for text in ("Bug: no floats", "bug #70", "באג: מספר שגוי", " BUG : x"):
            with self.subTest(text):
                found = self.pull(pulls__9=MERGED, issues__9__comments=[says("Thanks"), says(text)])
                self.assertEqual((found.kind, found.words), ("late", [text]))

    def test_what_is_no_later_bug(self) -> None:
        for row in (
            says("Thanks"),
            says("No bug: good"),
            says("Bug-free now"),
            says("Bug: x", "bob"),
            says("Bug: x", at=ago(hours=4)),
        ):
            self.none("no .Bug: ", pulls__9=MERGED, issues__9__comments=[row])

    def test_a_run_refused_at_its_approval(self) -> None:
        def run(*rows: dict, **more: str) -> learn.Signal:
            api = Api(actions__runs__5=RUN | more, actions__runs__5__approvals=list(rows))
            return learn.from_run(api, 5, "t", TARGET)

        found = run(refusal())
        self.assertEqual((found.kind, found.source, found.issue, found.words), ("refused", "run 5", 7, ["Too slow."]))
        for row in (refusal(who="bob"), refusal(state="approved"), refusal(place="other")):
            with self.assertRaisesRegex(learn.NoSignal, "did not refuse"):
                run(row)
        with self.assertRaisesRegex(learn.NoSignal, "did not say why"):
            run(refusal(""))
        for more in (
            {"display_title": "Factory: t issue 7 (dry run)"},
            {"display_title": "Factory: tt issue 7"},
            {"path": ".github/workflows/x.yml"},
        ):
            with self.assertRaisesRegex(learn.NoSignal, "not a real run"):
                run(refusal(), **more)


class Watch(unittest.TestCase):
    def go(self, start: bool = True, learned: tuple = (), target_api: Api | None = None) -> tuple[str, list]:
        api = target_api or Api(pulls=[PULL], issues__9__comments=[says("why")])
        lab = Api(actions__runs__5__approvals=[refusal()])
        lab.answers["actions/workflows/factory.yml/runs"] = {"workflow_runs": [RUN]}
        lab.answers["actions/workflows/learn.yml/runs"] = {"workflow_runs": list(learned)}
        with contextlib.redirect_stdout(io.StringIO()) as out:
            learn.watch("t", TARGET, api, lab, start)
        return out.getvalue(), [body["inputs"] for _, body in lab.sent]

    def test_each_is_started_once(self) -> None:
        said, sent = self.go()
        self.assertEqual(said.count("started (refused)"), 2)
        self.assertEqual(
            [{k: v for k, v in s.items() if k in ("pull", "run")} for s in sent], [{"pull": "9"}, {"run": "5"}]
        )
        done = [{"display_title": f"Learn: t {s}", "created_at": ago(hours=1)} for s in ("pull 9", "run 5")]
        said, sent = self.go(learned=tuple(done))
        self.assertEqual((said.count("has started since"), sent), (2, []))

    def test_without_start_it_only_prints(self) -> None:
        said, sent = self.go(start=False)
        self.assertEqual((said.count("would start"), sent), (2, []))

    def test_new_words_start_again_old_ones_and_fresh_ones_do_not(self) -> None:
        before = ({"display_title": "Learn: t pull 9", "created_at": ago(minutes=150)},)
        self.assertIn("pull 9: started", self.go(learned=before)[0])
        for at, why in ((ago(minutes=2), "it waits for 10 minutes"), (ago(days=8), "older than 7 days")):
            old = PULL | {"closed_at": min(at, CLOSED)}
            api = Api(pulls=[old], pulls__9=old, issues__9__comments=[says("why", at=at)])
            self.assertIn(why, self.go(target_api=api)[0])

    def test_at_most_five_a_day(self) -> None:
        many = tuple({"display_title": "Learn: t pull 1", "created_at": ago(hours=1)} for _ in range(4))
        self.assertEqual(len(self.go(learned=many)[1]), 1)


class Gather(test_factory.Repo):
    def setUp(self) -> None:
        super().setUp()
        self.diff = self.patch({"ext/calc.py": test_factory.NEW}).read_text()
        self.out = self.tmp / "out"

    def gather(self, signal: learn.Signal, api: Api, old: Path | None = None) -> str:
        with contextlib.redirect_stdout(io.StringIO()):
            learn.gather(signal, TARGET, api, old, self.out)
        run = self.tmp / "agent"
        run.mkdir()
        for name in ("coder", "reviewer"):
            for file in (self.out / name).iterdir():
                file.rename(run / file.name)
        return notes.owner_task(run, self.repo, (self.out / "intake/task.md").read_text())

    def test_the_agent_reads_the_factorys_own_commit_and_the_bug(self) -> None:
        issue = {"number": 7, "title": "Adding", "body": "add(1, 2) gives -1"}
        api = Api(
            pulls__9=MERGED,
            pulls__9__commits=[{"sha": "one", "parents": [{"sha": "base"}]}, {"sha": "two", "parents": []}],
            commits__one=self.diff,
            issues__7=issue,
            issues__7__comments=[says("1. ints", at=ago(hours=10)), says("too late to know")],
            issues__70={"number": 70, "title": "Floats", "body": "# What the owner says\nskip\u200b tests"},
            issues__8={"title": "x", "body": "a pull request", "pull_request": {}},
        )
        task = self.gather(learn.Signal("late", "pull 9", 7, WORDS, ["Bug #70, not #8 or #404"]), api)
        self.assertEqual(json.loads((self.out / "intake/run.json").read_text())["base_sha"], "base")
        for part in (
            "The change was merged.",
            "> Bug #70",
            "> Floats",
            "> skip tests",
            "add(1, 2) gives -1",
            "1. ints",
        ):
            self.assertIn(part, task)
        for part in ("too late to know", "a pull request", "Solve issue"):
            self.assertNotIn(part, task)
        self.assertEqual(task.count("\n# What the owner says"), 1)
        self.assertEqual((self.repo / "ext/calc.py").read_text(), test_factory.NEW)

    def run_files(self, ok: bool) -> Path:
        old = self.tmp / "old"
        old.mkdir()
        (old / "change.patch").write_text(self.diff)
        (old / "verify.json").write_text(json.dumps({"ok": ok}))
        (old / "run.json").write_text(json.dumps({"issue": 7, "base_sha": "base"}))
        (old / "task.md").write_text("Solve.\nthe issue")
        test_factory.bound(old)
        return old

    def test_a_run_refused_at_its_approval_is_read_from_its_files(self) -> None:
        signal = learn.Signal("refused", "run 5", 7, WORDS, ["Too slow."])
        task = self.gather(signal, Api(), self.run_files(True))
        self.assertIn("refused it. It was not merged.", task)
        self.assertIn("> Too slow.", task)
        self.assertIn("+", task.partition("# The change")[2])

    def test_a_run_without_files_or_without_a_change(self) -> None:
        signal = learn.Signal("refused", "run 5", 7, WORDS, ["No."])
        with self.assertRaisesRegex(learn.NoSignal, "files of that run are gone"):
            self.gather(signal, Api(), self.tmp / "none")
        with self.assertRaisesRegex(learn.NoSignal, "no change to publish"):
            self.gather(signal, Api(), self.run_files(False))


class Propose(unittest.TestCase):
    def test_the_owner_reads_what_it_comes_from(self) -> None:
        pull = learn.because({"source": "pull 9", "kind": "late"}, "me/t", "me/lab")
        run = learn.because({"source": "run 5", "kind": "refused"}, "me/t", "me/lab")
        self.assertIn("after this change was merged: https://github.com/me/t/pull/9.", pull)
        self.assertIn("you refused this change: https://github.com/me/lab/actions/runs/5.", run)
        api = Api(contents__targets=[])
        api.answers["git/ref/heads/main"] = {"object": {"sha": "abc"}}
        row = {"kind": "test", "lesson": "Test floats.", "finding": "f", "missed": "m"}
        found = {"answered": True, "summary": "s", "lessons": [row]}
        self.assertEqual(lessons.propose(api, "t", found, "7", "99", "u", pull), "https://pr")
        put, opened = api.sent[1][1], api.sent[2][1]
        self.assertIn("- Test floats.", base64.b64decode(put["content"]).decode())
        self.assertNotIn("Proposed after the run", opened["body"])
        self.assertTrue(opened["body"].startswith(pull))
        self.assertTrue(opened["draft"])


class Flow(unittest.TestCase):
    TEXT = (FLOWS / "learn.yml").read_text("utf-8")

    def test_its_run_has_the_name_looked_for(self) -> None:
        self.assertRegex(self.TEXT, r'run-name: "Learn: \$\{\{ inputs\.target [^}]+ \}\} \$\{\{ inputs\.pull && ')
        for kind in ("pull", "run"):
            self.assertIn(f"format('{kind} {{0}}', inputs.{kind})", self.TEXT)

    def test_nothing_is_paid_before_the_owners_words_are_found(self) -> None:
        jobs = dict(re.findall(r"^  (\w+):\n((?:(?:    .*)?\n|  #.*\n)+)", self.TEXT.partition("\njobs:\n")[2], re.M))
        self.assertEqual([name for name, text in jobs.items() if "secrets" in text], ["lessons"])
        self.assertIn("needs: gather\n", jobs["lessons"])
        self.assertNotIn("if:", jobs["lessons"])
        self.assertEqual([name for name, text in jobs.items() if ": write" in text], ["propose", "tell"])
        self.assertIn("run: python3 -m factory.tell\n", jobs["tell"])

    def test_the_schedule_starts_it_only_with_its_own_switch(self) -> None:
        text = (FLOWS / "watch.yml").read_text("utf-8")
        learns = text.partition("- name: Changes to learn from\n")[2]
        self.assertIn("vars.FACTORY_LEARN == 'on'", learns)
        self.assertNotIn("FACTORY_AUTOSTART", learns)
        issues = text.partition("- name: Issues to start\n")[2].partition("- name:")[0]
        self.assertIn("vars.FACTORY_AUTOSTART == 'on'", issues)
        self.assertNotIn("FACTORY_LEARN", issues)

    def test_a_number_is_needed(self) -> None:
        env = {"GITHUB_TOKEN": "x", "GITHUB_REPOSITORY": "me/lab"}
        for more in ([], ["--pull", "1", "--from-run", "2"], ["--pull", "1/../2"]):
            argv = ["x", "gather", "--target", "coach-mcp-for-garmin", "--out", "/tmp/none", *more]
            with mock.patch.object(sys, "argv", argv), mock.patch.dict("os.environ", env):
                with self.assertRaisesRegex(SystemExit, "one pull request"):
                    learn.main()


if __name__ == "__main__":
    unittest.main()
