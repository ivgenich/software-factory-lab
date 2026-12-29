"""Which labelled issues start a run."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from factory import watch  # noqa: E402

ISSUE = {"number": 7, "created_at": "2026-12-29T10:00:00Z"}
AT = "2026-12-29T12:00:00Z"
LATER = "2026-12-29T12:30:00Z"


def label(who: str = "me", at: str = AT, app: object = None, name: str = "factory") -> dict:
    return {
        "event": "labeled",
        "label": {"name": name},
        "actor": {"login": who},
        "created_at": at,
        "performed_via_github_app": app,
    }


class Watch(unittest.TestCase):
    def why(self, *events: dict, edited: str | None = None, runs: tuple = ()) -> str:
        return watch.why_not(ISSUE, list(events), edited, list(runs), "t", "me")

    def test_the_owners_label_starts_it(self) -> None:
        self.assertEqual(self.why(label()), "")
        self.assertEqual(self.why(label(), edited="2026-12-29T11:00:00Z"), "")

    def test_only_the_owner_can(self) -> None:
        for events in ([label("bob")], [label(), label("bob", LATER)], [label(app={"slug": "x"})], [label(name="bug")]):
            self.assertIn("did not set", self.why(*events))

    def test_a_label_that_came_with_the_issue_does_not_count(self) -> None:
        self.assertIn("came with", self.why(label(at=ISSUE["created_at"])))

    def test_text_changed_after_the_label_needs_it_again(self) -> None:
        renamed = {"event": "renamed", "created_at": LATER}
        self.assertIn("text changed", self.why(label(), edited=LATER))
        self.assertIn("text changed", self.why(label(), edited=AT))
        self.assertIn("text changed", self.why(label(), renamed))
        self.assertEqual(self.why(label(), renamed, label(at="2026-12-29T13:00:00Z")), "")

    def test_one_label_is_one_run(self) -> None:
        run = {"display_title": watch.run_name("t", 7), "created_at": LATER}
        self.assertIn("has started", self.why(label(), runs=(run,)))
        for other in ({"display_title": watch.run_name("t", 77)}, {"created_at": "2026-12-29T11:00:00Z"}):
            self.assertEqual(self.why(label(), runs=(run | other,)), "")

    def test_the_workflow_gives_its_run_the_name_looked_for(self) -> None:
        text = (ROOT / ".github/workflows/factory.yml").read_text("utf-8")
        self.assertIn('run-name: "Factory: ${{ inputs.target }} issue ${{ inputs.issue }}${{', text)


if __name__ == "__main__":
    unittest.main()
