"""Which labelled or answered issues start a run."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from factory import report, watch  # noqa: E402

ISSUE = {"number": 7, "created_at": "2026-12-29T10:00:00Z", "labels": [{"name": "factory"}]}
PLAIN = ISSUE | {"labels": []}
AT = "2026-12-29T12:00:00Z"
LATER = "2026-12-29T12:30:00Z"
LAST = "2026-12-29T13:00:00Z"
TARGET = {"owner": "me", "app_login": "app[bot]"}


def label(who: str = "me", at: str = AT, app: object = None, name: str = "factory") -> dict:
    return {
        "event": "labeled",
        "label": {"name": name},
        "actor": {"login": who},
        "created_at": at,
        "performed_via_github_app": app,
    }


def said(who: str, at: str, body: str = "1. yes", app: object = None) -> dict:
    return {"user": {"login": who}, "body": body, "created_at": at, "performed_via_github_app": app}


def ended(at: str = AT, stopped: bool = True, who: str = "app[bot]") -> dict:
    return said(who, at, report.comment("It ended.", "1. which?", {}, "u", stopped), {"slug": "app"})


def started(at: str, issue: int = 7) -> dict:
    return {"display_title": watch.run_name("t", issue), "created_at": at}


class Watch(unittest.TestCase):
    def why(
        self, *events: dict, edited: str | None = None, runs: tuple = (), said: tuple = (), issue=ISSUE, answers=True
    ) -> str:
        return watch.why_not(issue, list(events), list(said), edited, list(runs), "t", TARGET, answers)

    def test_the_owners_label_starts_it(self) -> None:
        self.assertEqual(self.why(label()), "")
        self.assertEqual(self.why(label(), edited="2026-12-29T11:00:00Z"), "")

    def test_only_the_owner_can(self) -> None:
        for events in ([label("bob")], [label(), label("bob", LATER)], [label(app={"slug": "x"})], [label(name="bug")]):
            self.assertIn("no label by the owner", self.why(*events))

    def test_a_label_that_was_taken_off_does_not_count(self) -> None:
        self.assertIn("no label by the owner", self.why(label(), issue=PLAIN))

    def test_a_label_that_came_with_the_issue_does_not_count(self) -> None:
        self.assertIn("came with", self.why(label(at=ISSUE["created_at"])))

    def test_text_changed_after_the_label_needs_it_again(self) -> None:
        renamed = {"event": "renamed", "created_at": LATER}
        self.assertIn("text changed", self.why(label(), edited=LATER))
        self.assertIn("text changed", self.why(label(), edited=AT))
        self.assertIn("text changed", self.why(label(), renamed))
        self.assertEqual(self.why(label(), renamed, label(at=LAST)), "")

    def test_one_label_is_one_run(self) -> None:
        self.assertIn("has started", self.why(label(), runs=(started(LATER),)))
        for other in (started(LATER, 77), started("2026-12-29T11:00:00Z")):
            self.assertEqual(self.why(label(), runs=(other,)), "")

    def test_the_owners_answer_starts_a_stopped_issue_again_with_or_without_the_label(self) -> None:
        talk = (ended(), said("me", LATER))
        run = started("2026-12-29T11:30:00Z")
        self.assertEqual(self.why(said=talk, runs=(run,), issue=PLAIN), "")
        self.assertEqual(self.why(label(at="2026-12-29T11:00:00Z"), said=talk, runs=(run,)), "")

    def test_without_its_switch_an_answer_starts_nothing(self) -> None:
        talk = (ended(), said("me", LATER))
        self.assertEqual(self.why(said=talk, issue=PLAIN, answers=False), "no label by the owner")
        run = started("2026-12-29T11:30:00Z")
        old = label(at="2026-12-29T11:00:00Z")
        self.assertIn("has started", self.why(old, said=talk, runs=(run,), answers=False))
        self.assertEqual(self.why(label(at=LAST), said=talk, runs=(run,), answers=False), "")

    def test_one_answer_is_one_run(self) -> None:
        talk = (ended(), said("me", LATER))
        self.assertIn("has started", self.why(said=talk, runs=(started(LAST),), issue=PLAIN))
        # The second run stopped too: the old answer is used up, a new one is not.
        self.assertIn("no answer", self.why(said=(*talk, ended(LAST)), issue=PLAIN))
        again = (*talk, ended(LAST), said("me", "2026-12-29T14:00:00Z"))
        self.assertEqual(self.why(said=again, runs=(started(LATER),), issue=PLAIN), "")

    def test_what_is_no_answer(self) -> None:
        for talk in (
            (),
            (said("me", LATER),),
            (said("me", AT), ended(LATER)),
            (ended(), said("bob", LATER)),
            (ended(), said("me", LATER, app={"slug": "x"})),
            (ended(stopped=False), said("me", LATER)),
            (ended(who="bob"), said("me", LATER)),
        ):
            with self.subTest(talk):
                self.assertIn("no answer", self.why(said=talk, issue=PLAIN))

    def test_text_changed_after_the_answer_needs_a_new_one(self) -> None:
        self.assertIn("text changed", self.why(said=(ended(), said("me", LATER)), edited=LAST, issue=PLAIN))

    def test_the_label_that_keeps_an_issue_out(self) -> None:
        out = ISSUE | {"labels": [{"name": "factory"}, {"name": "no-factory"}]}
        self.assertIn("no-factory", self.why(label(), said=(ended(), said("me", LATER)), issue=out))

    def test_which_issues_it_looks_at(self) -> None:
        class Api:
            def pages(self, path: str) -> list[dict]:
                if path.startswith("issues/comments"):
                    return [said(who, AT) | {"issue_url": f"https://x/issues/{n}"} for who, n in (("me", 2), ("b", 3))]
                rows = [{"number": n, "labels": []} for n in (2, 3)]
                return [*rows, {"number": 4, "labels": ISSUE["labels"]}, rows[0] | {"pull_request": {}}]

        self.assertEqual([r["number"] for r in watch.candidates(Api(), "me", True)], [2, 4])
        self.assertEqual([r["number"] for r in watch.candidates(Api(), "me", False)], [4])

    def test_the_workflow_gives_its_run_the_name_looked_for(self) -> None:
        text = (ROOT / ".github/workflows/factory.yml").read_text("utf-8")
        self.assertRegex(
            text, r'run-name: "Factory: \$\{\{ inputs\.target \|\| [^}]+ \}\} issue \$\{\{ inputs\.issue \}\}\$\{\{'
        )


if __name__ == "__main__":
    unittest.main()
