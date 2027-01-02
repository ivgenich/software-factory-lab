"""The issue that tells the owner of a failed run that nobody watched."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from factory import tell  # noqa: E402

RUN = {"display_title": "Factory: t issue 7", "html_url": "https://github.com/me/lab/actions/runs/5"}
JOBS = [
    {"name": "line / intake", "conclusion": "success"},
    {"name": "line / check / check", "conclusion": "failure"},
    {"name": "line / build / agent", "conclusion": "skipped"},
    {"name": "tell", "conclusion": None},
]


class Lab:
    def __init__(self, *approvals: str) -> None:
        self.answers = {
            "actions/runs/5": RUN,
            "actions/runs/5/jobs?per_page=100": {"jobs": JOBS},
            "actions/runs/5/approvals": [{"state": state} for state in approvals],
        }
        self.sent: list = []

    def call(self, method: str, path: str, body: object = None) -> object:
        if method == "GET":
            return self.answers[path]
        self.sent.append((path, body))
        return {"html_url": "https://issue"}


class Tell(unittest.TestCase):
    def test_it_names_the_owner_the_run_and_the_job_that_failed(self) -> None:
        for lab in (Lab(), Lab("approved")):
            self.assertEqual(tell.tell(lab, "5", "me"), "https://issue")
            [(path, body)] = lab.sent
            self.assertEqual((path, body["title"]), ("issues", "Run failed: Factory: t issue 7"))
            self.assertTrue(body["body"].startswith("@me "))
            self.assertIn(RUN["html_url"], body["body"])
            self.assertIn("failed: `line / check / check`\n", body["body"])

    def test_a_refusal_is_no_news_to_who_refused(self) -> None:
        lab = Lab("rejected")
        self.assertEqual((tell.tell(lab, "5", "me"), lab.sent), ("", []))

    def test_both_workflows_that_watch_starts_tell(self) -> None:
        for name in ("factory", "learn"):
            text = (ROOT / f".github/workflows/{name}.yml").read_text("utf-8")
            job = text.partition("\n  tell:\n")[2]
            with self.subTest(name):
                self.assertIn("!cancelled() && github.triggering_actor == 'github-actions[bot]'", job)
                self.assertIn("issues: write", job)
                self.assertIn("python3 -m factory.tell", job)


if __name__ == "__main__":
    unittest.main()
