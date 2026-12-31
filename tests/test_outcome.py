"""How a run ends: one of five words, and every way into each. No AI and no network."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import test_factory  # noqa: E402
from test_factory import NEW, TEST, Repo, sh  # noqa: E402
from test_review import FOUND, answer  # noqa: E402

from factory import publish, report, review, verify  # noqa: E402

DONE = {"status": "done", "title": "T", "requirements": [{"requirement": "r", "test": "t"}]}
ROW = {"module": "m", "fails_before": True, "passes_after": True, "proven_by": ["m.t"], "new_code": "ran"}
PASSED = {"ok": True, "evidence": "failed_before", "checks": [{"command": "lint", "passed": True}], "proof": [ROW]}
WEAK = PASSED | {"evidence": "not_loaded_before", "proof": [ROW | {"fails_before": False}]}
FAILED = PASSED | {"ok": False}
BAD_CHECK, STOPPED_CHECK = {"command": "lint", "passed": False}, {"command": "types", "passed": False, "ended": False}
HUNG = ROW | {"passes_after": False, "new_code": "not_finished"}
BROKEN = ROW | {"passes_after": False}
SUITE = {"state": "compared", "fails_now": ["a: b"]}
APPROVED = review.read(answer(verdict="approve"))
BLOCKED = review.read(answer(FOUND))

PASS, LOOK, UNABLE, NOTHING, STOP = publish.OUTCOMES
# (outcome, reasons, action, the last agent's answer, verify.json, the gate's problems, review.json, repaired)
TABLE = [
    (PASS, "", "pr", DONE, PASSED, [], APPROVED, False),
    (PASS, "", "pr", DONE, PASSED | {"suite": {"state": "timed_out", "reason": "r"}}, [], APPROVED, False),
    (LOOK, "review_blocked", "pr", DONE, PASSED, [], BLOCKED, False),
    (LOOK, "repair_not_reviewed", "pr", DONE, PASSED, [], BLOCKED, True),
    (LOOK, "weaker_evidence", "pr", DONE, WEAK, [], APPROVED, False),
    (LOOK, "weaker_evidence", "pr", DONE, WEAK | {"evidence": "not_finished_before"}, [], APPROVED, False),
    (LOOK, "suite_fails_now", "pr", DONE, PASSED | {"suite": SUITE}, [], APPROVED, False),
    (LOOK, "unstable_tests", "pr", DONE, PASSED | {"proof": [ROW | {"unstable": ["x"]}]}, [], APPROVED, False),
    (LOOK, "tests_lost", "pr", DONE, PASSED | {"removed_tests": ["x"]}, [], APPROVED, False),
    (LOOK, "tests_lost", "pr", DONE, PASSED | {"skipped_now": ["x"]}, [], APPROVED, False),
    (LOOK, "requirement_without_test", "pr", DONE | {"requirements": [{"requirement": "r", "test": " "}]}, PASSED, [],
     APPROVED, False),
    (LOOK, "review_blocked weaker_evidence", "pr", DONE, WEAK, [], BLOCKED, False),
    (UNABLE, "gate", "stop", DONE, PASSED, ["a secret"], APPROVED, False),
    (UNABLE, "checks", "stop", DONE, FAILED | {"checks": [BAD_CHECK]}, [], {}, False),
    (UNABLE, "tests", "stop", DONE, FAILED | {"proof": [BROKEN]}, [], {}, False),
    (UNABLE, "no_proof", "stop", DONE, FAILED | {"evidence": "none"}, [], {}, False),
    (UNABLE, "checks", "stop", DONE, FAILED | {"checks": [BAD_CHECK, STOPPED_CHECK]}, [], {}, False),
    (UNABLE, "tests", "stop", DONE, FAILED | {"proof": [HUNG, BROKEN]}, [], {}, False),
    (NOTHING, "thanks", "none", {"status": "thanks"}, {}, [], {}, False),
    (NOTHING, "duplicate", "stop", {"status": "duplicate", "original": 3}, {}, [], {}, False),
    (NOTHING, "no_change", "stop", {"status": "no_change", "question": "it is fixed"}, {}, [], {}, False),
    (STOP, "needs_answer", "stop", {"status": "needs_info", "question": "1. which?"}, {}, [], {}, False),
    (STOP, "budget", "stop", {"ended": "error_max_budget_usd"}, {}, [], {}, False),
    (STOP, "turns", "stop", {"ended": "error_max_turns"}, {}, [], {}, False),
    (STOP, "no_answer", "stop", {"ended": "no_answer"}, {}, [], {}, False),
    (STOP, "no_answer", "stop", {"ended": "success"}, {}, [], {}, False),
    (STOP, "agent_error", "stop", {"ended": "error"}, {}, [], {}, False),
    (STOP, "agent_error", "stop", {"ended": "error_during_execution"}, {}, [], {}, False),
    (STOP, "agent_job", "stop", {"ended": None}, {}, [], {}, False),
    (STOP, "verify_job", "stop", DONE, {}, [], {}, False),
    (STOP, "checks_stopped", "stop", DONE, FAILED | {"checks": [STOPPED_CHECK]}, [], {}, False),
    (STOP, "checks_stopped", "stop", DONE, FAILED | {"proof": [HUNG], "evidence": "none"}, [], {}, False),
    (STOP, "review", "none", DONE, PASSED, [], {}, False),
    (STOP, "review", "none", DONE, PASSED, [], review.read(answer(subtype="error_max_budget_usd")), False),
]  # fmt: skip
BLAME = ("test failed", "fails on", "proves the change", "did not pass")


class Outcome(unittest.TestCase):
    def test_every_way_into_every_outcome(self) -> None:
        for outcome, reasons, action, *given in TABLE:
            with self.subTest(outcome=outcome, reasons=reasons, given=given):
                found = publish.decide(*given)
                self.assertEqual((found.outcome, found.reasons), (outcome, reasons.split()))
                self.assertEqual(found.action, action)
                self.assertTrue(found.first.startswith(f"{outcome}: "))
                for word in ("correct", "is fixed"):
                    self.assertNotIn(word, found.first)
        for word in ("target_check", "cancelled"):
            found = publish.decide(DONE, PASSED, [], APPROVED, stopped=word)
            self.assertEqual((found.action, found.outcome, found.reasons), ("none", STOP, [word]))
        self.assertEqual({row[0] for row in TABLE}, set(publish.OUTCOMES))

    def test_a_limit_is_never_a_failed_test(self) -> None:
        for outcome, reasons, _, *given in TABLE:
            if outcome == STOP and reasons not in ("review", "checks_stopped"):
                found = publish.decide(*given)
                with self.subTest(reasons):
                    self.assertFalse([word for word in BLAME if word in found.first + found.detail])
        hung = publish.decide(DONE, FAILED | {"proof": [HUNG], "checks": [STOPPED_CHECK], "evidence": "none"}, [], {})
        self.assertIn("`m` did not run to its end", hung.detail)
        self.assertIn("`types` did not run to its end", hung.detail)
        self.assertIn("No test and no check failed", hung.detail)
        self.assertNotIn("fails on the new code", hung.detail)

    def test_no_proof_is_only_said_when_there_is_none(self) -> None:
        """Weaker evidence with another failure was called "nothing proves the change" before."""
        said = publish.decide(DONE, WEAK | {"ok": False, "checks": [BAD_CHECK]}, [], {}).detail
        self.assertIn("`lint` failed", said)
        self.assertNotIn("proves the change", said)
        old = {"ok": False, "checks": [], "proof": [ROW | {"fails_before": False}]}  # from before "evidence"
        self.assertIn("proves the change", publish.decide(DONE, old, [], {}).detail)
        old["proof"] = [BROKEN]
        self.assertNotIn("proves the change", publish.decide(DONE, old, [], {}).detail)

    def test_the_words_at_the_top_of_a_pull_request(self) -> None:
        def top(checked: dict, said: dict = APPROVED) -> str:
            body = report.pr_body(DONE, checked, {}, 7, "u", said, False, {}, {})
            return next(row for row in body.splitlines() if row.startswith(">"))

        self.assertTrue(top(PASSED).startswith("> **CHECKS_PASSED.** "))
        self.assertIn("None of this replaces your own review.", top(PASSED))
        self.assertNotRegex(top(PASSED), "(?i)correct|fixed|solved|whole test suite")
        sides = {"old_code": dict.fromkeys(("finished", "modules", "passed", "failed", "skipped"), 0)}
        late = sides | {"new_code": sides["old_code"], "state": "timed_out", "reason": "r"}
        self.assertIn("whole test suite was not, or not wholly, compared", top(PASSED | {"suite": late}))
        both = top(WEAK, BLOCKED)
        self.assertTrue(both.startswith("> **NEEDS_REVIEW: review this yourself before you merge it.** "))
        self.assertIn("still open. No test is known to run and fail on the old code.", both)

    def test_what_the_reviewer_could_not_do_is_on_the_page(self) -> None:
        def page(**more: object) -> list[str]:
            said = APPROVED | {"summary": "I could not run\nmy own tests."} | more
            return report.pr_body(DONE, PASSED, {}, 7, "u", said, False, {}, {}).splitlines()

        rows = page(refused_calls=2)
        self.assertIn("could not run all it wanted to", rows[1])
        self.assertIn("> I could not run", rows)
        self.assertTrue([row for row in rows if row.startswith("**Claude Code refused 2 of its commands")])
        for known in (0, None):  # None: a file from before this was counted
            rows = page(refused_calls=known)
            self.assertIn("> my own tests.", rows)
            self.assertNotRegex("\n".join(rows), "refused|all it wanted to")


class Stopped(Repo):
    def test_a_check_that_was_stopped_or_did_not_start_did_not_fail(self) -> None:
        self.target["checks"] = [["false"], ["no-such-program"], ["sleep", "9"], ["echo", "no-such is not installed"]]
        run = verify.run

        def quick(
            command: list[str], cwd: Path, timeout: float = 600, copy: verify.Copy | None = None
        ) -> tuple[bool, str]:
            return run(command, cwd, 1 if command[0] == "sleep" else timeout, copy)

        with mock.patch.object(verify, "run", quick):
            got = self.verified({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST})
        self.assertEqual([c["passed"] for c in got["checks"]], [False, False, False, True])
        self.assertEqual([c.get("ended") for c in got["checks"]], [None, False, False, None])

    def test_a_module_that_hangs_on_the_new_code(self) -> None:
        hangs = TEST.replace(
            "        self.assert", "        import time\n        add(1, 2) == 3 and time.sleep(60)\n        self.assert"
        )
        self.target["checks"] = [["true"]]
        patch, run = self.patch({"ext/calc.py": NEW, "ext/tests/test_calc.py": hangs}), verify.run
        with (
            mock.patch.object(verify, "run", lambda command, cwd, timeout=0, copy=None: run(command, cwd, 3, copy)),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            got = verify.verify(patch, self.repo, self.target)
        found = publish.decide(DONE, got, [], {})
        self.assertEqual((found.outcome, found.reasons), (STOP, ["checks_stopped"]))


class Preview(Repo):
    """The same words in the log, on the page, in the pull request and in the comment."""

    P = test_factory.Publish  # not by its name in this module, or its tests would run here again
    go, published, commit, code, approval = P.go, P.published, P.commit, P.code, P.approval
    before_publish, RUN, APPROVALS, GOOD, base, ask = P.before_publish, P.RUN, P.APPROVALS, P.GOOD, "", ()
    APPROVED, DONE, OK = APPROVED, DONE, PASSED

    def test_a_pull_request_that_passed_and_one_to_look_at(self) -> None:
        for checked, outcome, title in ((PASSED, PASS, "T (#7)"), (WEAK, LOOK, "NEEDS_REVIEW: T (#7)")):
            with self.subTest(outcome), mock.patch.object(self, "OK", checked):
                page = self.tmp / "page.md"
                with mock.patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": str(page)}):
                    out = self.go(DONE, checked, self.GOOD)
                self.assertIn(f"\noutcome: {outcome}", out)
                self.assertIn(f"> **{outcome}", page.read_text())
                (made, said), _ = self.published({})
                self.assertEqual(made[2]["title"], title)
                self.assertIn(f"> **{outcome}", made[2]["body"])
                self.assertIn(f"\n{outcome}: The factory opened a draft pull request.\n\n#9", said[2]["body"])
            sh(self.repo, "reset", "-q", "--hard", "HEAD^")

    def test_a_note_that_its_test_shows_needs_a_look(self) -> None:
        run = self.tmp / "run"
        run.mkdir()
        found = review.read(answer(FOUND | {"severity": "note", "test": "a test"}, verdict="approve"))
        for state, outcome in (("gone", PASS), ("shown", LOOK)):
            with self.subTest(state):
                (run / "review.json").write_text(json.dumps(found))
                proof = {"findings": [{"finding": 1, "severity": "note", "state": state, "before": "failed"}]}
                (run / "proof.json").write_text(json.dumps(proof))
                self.assertIn(f"\noutcome: {outcome}", self.go(DONE, PASSED, self.GOOD))
                (made, _), _ = self.published({})
                shown = "A test shows one of the reviewer's notes on this change" in made[2]["body"]
                self.assertEqual(shown, state == "shown")
            sh(self.repo, "reset", "-q", "--hard", "HEAD^")

    def test_the_approval_covers_all_that_decides(self) -> None:
        """Each file that can turn one outcome into another is in the digest."""
        self.go(DONE, PASSED, self.GOOD)
        run = self.tmp / "run"
        (run / "repair").mkdir()
        names = ["classify", "triage", "result", "cost", "verify", "review", "proof", "run"]
        for name in [*names, "repair/result", "repair/cost", "repair/verify"]:
            seen = publish.digest(run)
            (run / f"{name}.json").write_text(json.dumps({"other": 1}))
            self.assertNotEqual(publish.digest(run), seen, name)


if __name__ == "__main__":
    unittest.main()
