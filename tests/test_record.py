"""record.json: true for every kind of run, null for what is not known, and no text of an issue or an agent. No AI."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import test_factory  # noqa: E402
from test_factory import Repo, sh  # noqa: E402
from test_outcome import BAD_CHECK, DONE, FAILED, PASSED, ROW  # noqa: E402
from test_review import FOUND, answer  # noqa: E402
from test_targets import FLOWS  # noqa: E402

from factory import classify, notes, publish, record, review, triage  # noqa: E402
from factory.common import spent  # noqa: E402

TEXT = "Free text, with sk-ant-0123456789abcdefghij in it"
# As Claude Code 2.1.358 answers; "usage" is all 0 when the budget is spent.
MODEL = {"inputTokens": 100, "outputTokens": 5, "cacheReadInputTokens": 20, "cacheCreationInputTokens": 10}
USED = {"num_turns": 3, "duration_ms": 1600, "modelUsage": {"claude-opus-5-6": MODEL}, "usage": {"input_tokens": 0}}
USED |= {"permission_denials": [{"tool_name": "Bash", "tool_input": {"command": TEXT}}]}
LISTS = {
    "removed_tests": [TEXT],
    "changed_tests": [{"test": TEXT, "assertions_before": 1, "assertions_now": 0}],
    "skipped_now": [],
}
SUITE = {
    "state": "compared",
    "fails_now": [TEXT],
    "failed_already": [],
    "unstable": [],
    "not_compared": [],
    "seconds": 9,
}
CHECKED = PASSED | LISTS | {"suite": SUITE, "proof": [ROW | {"proven_by": [TEXT], "unstable": []}]}
JOBS = ("intake", "check", "classify", "triage", "build", "verify", "review", "prove", "repair")


class Record(Repo):
    def setUp(self) -> None:
        super().setUp()
        self.run_dir = self.tmp / "run"
        self.write("run", {"issue": 7, "base": "main", "base_sha": "b" * 40, "labels": [TEXT]})
        self.jobs = dict.fromkeys(JOBS, "success") | {"prove": "skipped", "repair": "skipped"}

    def write(self, name: str, value: object) -> None:
        file = self.run_dir / f"{name}.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(value))

    def built(self, verify: dict | None = CHECKED, reviewer: dict | None = None) -> None:
        """The files of a run that got to its review, with text that may not leave them."""
        self.write(
            "classify",
            classify.read(answer(**USED) | {"structured_output": {"kind": "bug", "reason": TEXT}}, [], False),
        )
        said = {"decision": "go", "reason": TEXT, "question": TEXT}
        self.write("triage", triage.read(answer(**USED) | {"structured_output": said}))
        self.write("cost", spent(answer(**USED)))
        self.write("result", DONE | {"summary": TEXT, "title": TEXT})
        (self.run_dir / "change.patch").write_text(TEXT)
        (self.run_dir / "task.md").write_text(TEXT)
        if verify:
            self.write("verify", verify)
        if reviewer:
            self.write("review", reviewer)

    def record(self, **env: str) -> dict:
        """What the preview's step writes. The outcome is that of publish.decide on the same files."""
        test_factory.bound(self.run_dir)
        chosen = publish.published_change(self.run_dir)
        checked, said = publish.read(chosen / "verify.json"), publish.read(self.run_dir / "review.json")
        found = publish.decide(publish.answered(self.run_dir, chosen), checked, [], said, chosen != self.run_dir)
        given = {"OUTCOME": found.outcome, "REASONS": " ".join(found.reasons), "ACTION": found.action, "ISSUE": "7"}
        given |= {"GITHUB_RUN_ID": "99", "GITHUB_RUN_ATTEMPT": "2", "RUN_URL": "https://e/99", "ASK": "--ask"}
        given |= {"NEEDS": json.dumps({job: {"result": r, "outputs": {"why": TEXT}} for job, r in self.jobs.items()})}
        return self.main("preview", "--target", "coach-mcp-for-garmin", "--run", self.run_dir, **given | env)

    def main(self, *args: object, **env: str) -> dict:
        out = self.tmp / "out/record.json"
        out.unlink(missing_ok=True)
        with (
            mock.patch.object(sys, "argv", ["record", *map(str, args), "--out", str(out)]),
            mock.patch.dict("os.environ", env),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            record.main()
        text = out.read_text()
        for word in ("Free text", "sk-ant", "calc.py"):
            self.assertNotIn(word, text)
        return json.loads(text)

    def test_a_run_that_passed(self) -> None:
        self.built(reviewer=review.read(answer(verdict="approve", **USED)))
        got = self.record()
        self.assertEqual((got["format"], got["outcome"]), (1, "NEEDS_REVIEW"))
        self.assertEqual(got["reasons"], ["suite_fails_now", "tests_lost"])
        self.assertEqual(got["run"], {"id": 99, "attempt": 2, "url": "https://e/99"})
        self.assertEqual((got["repository"], got["issue"]), ("ivgenich/coach-mcp-for-garmin", 7))
        self.assertEqual(got["base_commit"], "b" * 40)
        self.assertEqual(got["patch_sha256"], hashlib.sha256(TEXT.encode()).hexdigest())
        self.assertEqual((got["change_of"], got["repairs"], got["cost_usd"]), ("coder", 0, 1.6))
        self.assertEqual(got["cost_missing"], [])
        coder = got["agents"]["coder"]
        self.assertEqual((coder["models"], coder["ended"]), (["claude-opus-5-6"], "success"))
        self.assertEqual((coder["cost_usd"], coder["duration_ms"], coder["turns"]), (0.4, 1600, 3))
        self.assertEqual(coder["refused_calls"], 1)
        self.assertEqual(coder["tokens"], {"input": 100, "output": 5, "cache_read": 20, "cache_write": 10})
        self.assertEqual(coder["prompt"], sh(FLOWS, "rev-parse", "HEAD:agent/coder.md").strip())
        self.assertRegex(got["versions"]["lab"], "^[0-9a-f]{40}$")
        self.assertRegex(got["versions"]["settings"]["json"], "^[0-9a-f]{40}$")
        self.assertIsNone(got["versions"]["settings"]["lessons.md"])
        self.assertEqual((got["evidence"]["kind"], got["evidence"]["proven_tests"]), ("failed_before", 1))
        self.assertEqual(got["checks"], {"passed": 1, "failed": 0, "not_ended": 0})
        self.assertEqual((got["suite"]["state"], got["suite"]["fails_now"]), ("compared", 1))
        self.assertEqual(got["review"], {"outcome": "APPROVED", "findings": []})
        self.assertEqual(got["artifacts"], ["intake", "coder-checked", "classify", "triage", "coder", "reviewer"])
        self.assertEqual(
            (got["approval"], got["publication"], got["pull_request"]), ("not_given", "not_published", None)
        )
        self.assertEqual(self.record(ASK="")["approval"], "not_asked")

    def test_a_repair(self) -> None:
        self.built(reviewer=review.read(answer(FOUND | {"problem": TEXT, "test": TEXT}, **USED)))
        self.write("proof", {"findings": [{"finding": 1, "state": "shown", "reason": TEXT}]})
        self.write("repair/proof", {"findings": [{"finding": 1, "state": "gone", "reason": TEXT}]})
        self.write("repair/cost", spent(answer(**USED | {"total_cost_usd": None})))
        self.write("repair/result", DONE)
        self.write("repair/verify", CHECKED | {"suite": {"state": "not_run", "reason": TEXT}})
        (self.run_dir / "repair/change.patch").write_text("repaired")
        got = self.record()
        self.assertEqual((got["change_of"], got["repairs"], got["cost_missing"]), ("repair", 1, ["repair"]))
        self.assertEqual(got["patch_sha256"], hashlib.sha256(b"repaired").hexdigest())
        finding = {"severity": "blocking", "test": "shown", "test_after_repair": "gone"}
        self.assertEqual(got["review"], {"outcome": "BLOCKED", "findings": [finding]})
        self.assertEqual((got["suite"]["state"], got["suite"]["fails_now"]), ("not_run", None))

    def test_a_failed_check_and_a_failed_review(self) -> None:
        self.built(FAILED | LISTS | {"checks": [BAD_CHECK], "proof": CHECKED["proof"]})
        self.jobs |= {"review": "skipped"}
        got = self.record()
        self.assertEqual((got["outcome"], got["reasons"], got["patch_sha256"]), ("UNABLE_TO_FIX", ["checks"], None))
        self.assertEqual((got["checks"]["failed"], got["review"], got["suite"]), (1, None, None))
        self.built(reviewer=review.read(answer(subtype="error_max_budget_usd", **USED)))
        got = self.record()
        self.assertEqual((got["outcome"], got["reasons"], got["approval"]), ("NOT_FINISHED", ["review"], "not_needed"))
        self.assertEqual(got["review"], {"outcome": "REVIEW_FAILED", "findings": None})
        self.assertEqual(got["agents"]["reviewer"]["ended"], "error_max_budget_usd")
        self.assertIsNone(got["patch_sha256"])

    def test_a_change_the_gate_refused_was_not_reviewed(self) -> None:
        self.built({"ok": False, "gate": [TEXT], "proof": [], "checks": []})
        self.jobs |= {"review": "failure"}  # its script stops when the gate refuses, before the agent starts
        got = self.record()
        self.assertEqual((got["review"], got["cost_missing"]), (None, []))

    def test_a_stop_before_the_coder(self) -> None:
        said = {"decision": "needs_info", "reason": TEXT, "question": TEXT}
        self.write("triage", triage.read(answer(**USED) | {"structured_output": said}))
        self.jobs |= dict.fromkeys(("build", "verify", "review"), "skipped")
        got = self.record()
        self.assertEqual((got["outcome"], got["reasons"]), ("NOT_FINISHED", ["needs_answer"]))
        self.assertEqual((got["change_of"], got["agents"]["coder"], got["evidence"]), (None, None, None))

    def test_a_run_without_a_preview(self) -> None:
        """The target was not ready, the run was cancelled, or the preview broke down: no agent's file is needed."""
        self.jobs = {"intake": "success", "check": "failure", "classify": "skipped", "repair": "skipped"}
        got = self.record(OUTCOME="", REASONS="", ACTION="", STOPPED="target_check")
        self.assertEqual((got["outcome"], got["reasons"]), ("NOT_FINISHED", ["target_check"]))
        self.assertEqual((got["cost_usd"], got["cost_missing"], got["repairs"]), (None, [], 0))
        self.assertEqual((got["approval"], got["jobs"]["check"]), ("not_needed", "failure"))
        self.built(None)
        self.jobs = {"build": "success", "verify": "cancelled", "review": "cancelled", "repair": "cancelled"}
        got = self.record(OUTCOME="", ACTION="", STOPPED="cancelled")
        self.assertEqual((got["reasons"], got["change_of"], got["repairs"]), (["cancelled"], "coder", None))
        self.assertEqual((got["review"], got["cost_missing"], got["cost_usd"]), (None, ["reviewer", "repair"], 1.2))
        self.assertEqual(self.record(OUTCOME="", ACTION="")["reasons"], ["preview"])

    def test_what_is_missing_is_null(self) -> None:
        for file in self.run_dir.iterdir():
            file.unlink()
        env = dict.fromkeys(
            ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "RUN_URL", "ISSUE", "NEEDS", "OUTCOME", "ACTION"), ""
        )
        got = self.record(**env, STOPPED="intake")
        nulls = (
            "issue",
            "base_commit",
            "patch_sha256",
            "change_of",
            "repairs",
            "evidence",
            "checks",
            "suite",
            "review",
        )
        for name in (*nulls, "pull_request", "cost_usd", "jobs"):
            self.assertIsNone(got[name], name)
        self.assertEqual(got["run"], dict.fromkeys(("id", "attempt", "url")))
        self.assertEqual(set(got["agents"].values()), {None})
        self.write("cost", {"cost_usd": "1", "turns": True, "ended": TEXT, "models": [TEXT], "tokens": 5})
        coder = self.record(**env)["agents"]["coder"]
        for name in ("claude_code", "ended", "cost_usd", "duration_ms", "turns"):
            self.assertIsNone(coder[name], name)
        self.assertEqual((coder["models"], set(coder["tokens"].values())), ([None], {None}))
        with mock.patch.object(record, "git", side_effect=RuntimeError):
            self.assertIsNone(self.record(**env)["versions"]["lab"])

    def test_what_became_of_it(self) -> None:
        self.built(reviewer=review.read(answer(verdict="approve")))
        before = self.record()
        file = self.tmp / "record.json"
        file.write_text(json.dumps(before))
        for env, *want in (
            (
                {"APPROVAL": "approved", "PUBLICATION": "pull_request", "PULL_REQUEST": "9"},
                "approved",
                "pull_request",
                9,
            ),
            ({"APPROVAL": "not_valid", "PUBLICATION": "", "PULL_REQUEST": ""}, "not_valid", "not_published", None),
            ({"APPROVAL": "", "PUBLICATION": "", "PULL_REQUEST": ""}, None, "not_published", None),
        ):
            got = self.main("published", "--file", file, **env, GITHUB_RUN_ATTEMPT="3")
            self.assertEqual([got["approval"], got["publication"], got["pull_request"]], want)
            self.assertEqual((got["run"]["attempt"], got["outcome"]), (3, before["outcome"]))

    def test_a_record_that_fails_says_so_without_the_text(self) -> None:
        file = self.tmp / "record.json"
        file.write_text(TEXT)
        with self.assertRaisesRegex(SystemExit, r"^There is no record of this run: JSONDecodeError\."):
            self.main("published", "--file", file)


class Used(unittest.TestCase):
    def test_every_reader_keeps_what_the_answer_says(self) -> None:
        with mock.patch.dict("os.environ", {"CLAUDE_CODE_VERSION": "2.1.352"}):
            for read in (triage.read, review.read, notes.read_release_note, notes.read_lessons, spent):
                got = read({"subtype": "error_max_budget_usd", "is_error": True, "total_cost_usd": 0.4} | USED)
                self.assertEqual((got["ended"], got["claude_code"]), ("error_max_budget_usd", "2.1.352"))
                self.assertEqual((got["tokens"]["input"], got["duration_ms"], got["cost_usd"]), (100, 1600, 0.4))
                self.assertEqual(got["refused_calls"], 1)
                empty = read({})
                self.assertEqual((empty["ended"], empty["models"], empty["cost_usd"]), ("no_answer", None, None))
                self.assertIsNone(empty["refused_calls"])
                self.assertEqual(set(empty["tokens"].values()), {None})

    def test_two_models_are_added_up_and_a_gap_is_no_zero(self) -> None:
        got = spent({"modelUsage": {"b": MODEL, "a": MODEL | {"outputTokens": None}}})
        self.assertEqual((got["models"], got["tokens"]["input"], got["tokens"]["output"]), (["a", "b"], 200, None))


class Outputs(Repo):
    """What the publish job tells the record, also when it stops halfway."""

    P = test_factory.Publish  # not by its name in this module, or its tests would run here again
    go, published, commit, code, approval = P.go, P.published, P.commit, P.code, P.approval
    before_publish, RUN, APPROVALS, GOOD, base, ask = P.before_publish, P.RUN, P.APPROVALS, P.GOOD, "", ()
    APPROVED, DONE, OK = P.APPROVED, P.DONE, P.OK

    def said(self, there: dict) -> dict[str, str]:
        output = self.tmp / "output"
        output.write_text("")
        with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}), contextlib.suppress(SystemExit):
            self.published(there)
        rows = dict(row.split("=", 1) for row in output.read_text().splitlines())
        return {name: rows.get(name, "") for name in ("approval", "publication", "pull_request")}

    def test_each_end_of_the_job(self) -> None:
        done = {"approval": "approved", "publication": "pull_request", "pull_request": "9"}
        halfway = publish.GitHubError(500, "x")
        for there, want in (
            ({self.APPROVALS: []}, {"approval": "not_valid", "publication": "", "pull_request": ""}),
            ({self.APPROVALS: halfway}, dict.fromkeys(done, "")),
            ({"issues/7": {"state": "closed"}}, done | {"publication": "", "pull_request": ""}),
            ({"pulls": halfway}, done | {"publication": "unfinished", "pull_request": ""}),
            ({"issues/7/comments": halfway}, done),
        ):
            with self.subTest(want):
                self.assertEqual(self.said(there), want)
            sh(self.repo, "reset", "-q", "--hard", "HEAD^" if want["publication"] else "HEAD")
        with mock.patch.object(self, "DONE", {"status": "no_change", "question": "q"}):
            self.assertEqual(self.said({}), done | {"publication": "comment", "pull_request": ""})

    def test_the_preview_gives_its_word_to_the_record(self) -> None:
        output, said = self.tmp / "output", {"status": "done", "requirements": [{"requirement": "r", "test": ""}]}
        with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}):
            self.go(said, PASSED | LISTS, self.GOOD)
        reasons = "tests_lost requirement_without_test"
        self.assertIn(f"outcome=NEEDS_REVIEW\nreasons={reasons}\n", output.read_text())


class Flows(unittest.TestCase):
    def steps(self, file: str, job: str) -> list[str]:
        text = (FLOWS / file).read_text().split(f"\n  {job}:\n")[1]
        return re.split(r"\n  [a-z-]+:\n", text)[0].split("\n      - ")

    def test_the_preview_writes_it_after_a_failure_and_a_failure_of_it_stops_nothing(self) -> None:
        steps = self.steps("line.yml", "preview")
        self.assertIn("id: preview", steps[-3])
        for step in steps[-2:]:
            self.assertIn("if: ${{ !cancelled() }}\n        continue-on-error: true\n", step)
        self.assertIn("factory.record preview", steps[-2])
        self.assertIn("name: record\n          path: record\n          if-no-files-found: error", steps[-1])
        outputs = (FLOWS / "line.yml").read_text().split("    outputs:\n")[1].split("\npermissions")[0]
        self.assertNotIn("record", outputs)

    def test_a_cancelled_run_and_one_that_intake_stopped(self) -> None:
        job = "\n      - ".join(self.steps("line.yml", "unfinished"))
        self.assertIn("if: ${{ cancelled() || needs.intake.result == 'failure' }}", job)
        self.assertIn("    permissions:\n      contents: read\n    steps:", job)
        self.assertNotIn("secrets.", job)
        pattern = "".join(re.findall(r'pattern: "\{(.*)\}"', job)[0]) + "," + re.findall(r'pattern: "\{(.*)\}"', job)[1]
        self.assertEqual(set(pattern.split(",")), set(record.ARTIFACTS) | set(record.AGENTS))

    def test_the_publish_job_gets_no_new_right_and_does_not_read_it(self) -> None:
        steps = self.steps("factory.yml", "publish")
        self.assertIn("    permissions:\n      contents: read\n      actions: read #", steps[0])
        at = next(n for n, step in enumerate(steps) if "id: publish" in step)
        self.assertEqual(at, len(steps) - 4)
        self.assertNotIn("name: record", "".join(steps[: at + 1]))
        for step in steps[at + 1 :]:
            self.assertIn("if: ${{ always() }}\n        continue-on-error: true\n", step)
            self.assertNotIn("TOKEN", step)
        self.assertNotIn("record.json", Path(publish.__file__).read_text())


if __name__ == "__main__":
    unittest.main()
