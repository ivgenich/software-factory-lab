"""Runners that write a report file: what real ones reported (tests/recorded), and the proof with one that is here."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_factory import Repo, sh  # noqa: E402
from test_review import FOUND  # noqa: E402
from test_targets import JAIL  # noqa: E402

from factory import check_target, common, evidence, jest, junit, prove, suite, verify  # noqa: E402

RECORDED = Path(__file__).resolve().parent / "recorded"
PYTEST = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "--junitxml={report}", "{path}"]
# Each recorded file of tests: the state of the run, the state of each test, and the tests of which a fixture failed.
IN_PYTEST: dict[str, tuple[str, dict[str, str], list[str]]] = {
    "names": (
        "ran",
        {
            "test_p[1]": "passed",
            "test_p[2]": "failed",
            "test_p[x::y]": "passed",
            "TestA.test_same": "passed",
            "TestB.test_same": "failed",
        },
        [],
    ),
    "one_id_twice": ("ran", {"test_p[x0]": "passed", "test_p[x1]": "failed"}, []),
    "skips": (
        "ran",
        {"test_skip": "skipped", "test_xfail": "skipped", "test_xpass": "passed", "test_xpass_strict": "failed"},
        [],
    ),
    "fixtures": (
        "not_loaded",
        {"test_both": "failed", "test_ok": "passed"},
        ["test_early", "test_late", "test_missing"],
    ),
    "unittest_classes": (
        "not_loaded",
        {"T.test_ok": "passed", "T.test_sub": "failed", "T.test_sub_skip": "skipped", "T.test_unexpected": "failed"},
        ["U.test_u"],
    ),
    "import_error": ("not_loaded", {}, []),
    "syntax_error": ("not_loaded", {}, []),
    "collection_error": ("not_loaded", {}, []),
    "no_tests": ("no_tests", {}, []),
    "module_skipped": ("ran", {}, []),
    "stopped": ("not_finished", {}, []),
    "crash": ("not_finished", {}, []),
}


def recorded(name: str) -> dict[str, dict]:
    return json.loads((RECORDED / f"{name}.json").read_text("utf-8"))


def played(case: dict, target: dict, module: str) -> dict:
    """The run of MODULE when the target's command ends and reports as in the recording."""

    def read(name: str) -> str:
        if case["report"] is None:
            raise OSError(name)
        return case["report"]

    with mock.patch.object(jest, "source", return_value=case.get("source", "")):
        return jest.as_run(jest.run(module, Path("/repo"), target, lambda *_: (case["exit"] == 0, ""), read)[0])


class Pytest(unittest.TestCase):
    TARGET = {"test_format": "pytest", "test_command": PYTEST, "test_cwd": "."}

    def same(self, run: dict, name: str) -> None:
        state, tests, broken = IN_PYTEST[name]
        self.assertEqual(run["state"], state)
        self.assertEqual(run["tests"], {f"test_it.{test}": found for test, found in tests.items()})
        self.assertEqual(run.get("broken", []), [f"test_it.{test}" for test in broken])
        failed = {f"test_it.{t}" for t, found in tests.items() if found == "failed"} | set(run.get("broken", []))
        self.assertEqual(run["failed"], failed if tests or state == "ran" else None)

    def test_what_pytest_reported(self) -> None:
        cases = recorded("pytest-9.2.0")
        self.assertEqual(cases.keys(), IN_PYTEST.keys())
        for name, case in cases.items():
            with self.subTest(name):
                self.same(played(case, self.TARGET, "test_it.py"), name)
        skipped = played(cases["module_skipped"], self.TARGET, "test_it.py")
        self.assertEqual(evidence.state_of(skipped, "test_it.test_a"), "skipped")

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest is not installed here")
    def test_the_pytest_that_is_here_reports_the_same(self) -> None:
        for name, case in recorded("pytest-9.2.0").items():
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                (Path(folder) / "test_it.py").write_text(case["source"])
                with contextlib.redirect_stdout(io.StringIO()):
                    found = verify.run_module(None, "test_it.py", Path(folder), self.TARGET, 60, True)
                self.same(found, name)

    def test_a_report_that_is_not_pytests_is_not_believed(self) -> None:
        bomb = '<!DOCTYPE a [<!ENTITY b "bbbbbbbb">]><testsuites><testcase name="&b;"/></testsuites>'
        for text in (bomb, "", "{}", "<testsuites>", '<testsuites><testcase name="a"/>'):
            with self.subTest(text), self.assertRaises(ValueError):
                junit.outcome(text)
            run = played({"exit": 0, "report": text}, self.TARGET, "test_it.py")
            self.assertEqual((run["state"], run["failed"]), ("not_finished", None))

    def test_a_command_that_fails_without_a_failed_test_did_not_pass(self) -> None:
        case = {"exit": 1, "report": '<testsuites><testcase classname="test_it" name="test_a"/></testsuites>'}
        self.assertEqual(played(case, self.TARGET, "test_it.py")["broken"], [evidence.COMMAND])
        self.assertEqual(played(case | {"exit": 0}, self.TARGET, "test_it.py")["state"], "ran")

    def test_it_runs_in_the_folder_of_the_settings(self) -> None:
        for module, path in (("app/tests/test_a.py", "tests/test_a.py"), ("lib/test_a.py", "../lib/test_a.py")):
            with self.subTest(module):
                start = mock.Mock(return_value=(True, ""))
                jest.run(module, Path("/repo"), self.TARGET | {"test_cwd": "app"}, start, lambda _: "")
                command, folder = start.call_args.args
                self.assertEqual((command[-1], folder), (path, Path("/repo/app")))
                self.assertRegex(command[-2], r"^--junitxml=/repo/\.factory-report-\w+\.json$")

    def test_a_fixture_that_breaks_beside_a_broken_one_is_seen_in_the_suite(self) -> None:
        run = {"state": "not_loaded", "failed": {"m.test_a"}, "tests": {}, "groups": [], "unnamed": 0, "hidden": 0}
        old, new = ({"m.py": run | {"broken": names}} for names in (["m.test_a"], ["m.test_a", "m.test_b"]))
        found = suite.compare(old, new)
        self.assertEqual(found["fails_now"], ["m.py: test_b (its set-up)"])
        self.assertEqual(found["failed_already"], ["m.py: test_a (its set-up)"])


class Jest(unittest.TestCase):
    def test_a_hook_that_fails_beside_a_test_that_failed_before(self) -> None:
        """Jest 30.5.2 says so only in the message of the module: every test of this one but "e bad" passed."""
        rows = [{"fullName": n, "status": s} for n, s in (("d a", "passed"), ("e bad", "failed"), ("ok", "passed"))]
        test = "  ● e › bad\n\n    expect(received).toBe(expected)\n\n    Expected: 2\n    Received: 1"
        for message, broken in ((test, []), (f"{test}\n\n\n  ● Test suite failed to run\n\n    up\n", [jest.HOOKS])):
            with self.subTest(broken=broken):
                module = {"status": "failed", "message": message, "assertionResults": rows}
                run = jest.as_run(jest.outcome({"testResults": [module]}))
                self.assertEqual(run["failed"], {"e bad", *broken})
                self.assertEqual(run["state"], "not_loaded" if broken else "ran")


NODE_PROJECT = os.environ.get("VITEST_PROJECT", "")  # a folder with Vitest in its node_modules, to try the real one
VITEST = ["node_modules/.bin/vitest", "run", "--reporter=json", "--outputFile={report}", "{path}"]
IN_VITEST: dict[
    str, tuple[str, dict[str, str], bool | str]
] = {  # the last one: whether a hook failed beside a failed test
    "names": (
        "ran",
        {"top": "passed", "twice": "failed", "each 1": "passed", "each 2": "failed"}
        | {"a same": "passed", "a b same": "failed"},
        False,
    ),
    "skips": (
        "ran",
        {"ok": "passed", "skip": "skipped", "todo": "skipped", "whole x": "skipped", "fails": "skipped"},
        False,
    ),
    "only_skips": ("ran", {"skip": "skipped"}, False),
    "before_all": ("not_loaded", {}, False),
    "before_all_beside_a_failure": ("not_loaded", {"d x": "skipped", "bad": "failed"}, True),
    "after_all_beside_a_failure": ("not_loaded", {"d x": "passed", "bad": "failed"}, True),
    "before_each": ("ran", {"d x": "failed", "ok": "passed"}, False),
    "import_error": ("not_loaded", {}, False),
    "syntax_error": ("not_loaded", {}, False),
    "error_in_describe": ("not_loaded", {}, False),
    "no_tests": ("no_tests", {}, False),
    "empty_describe": ("no_tests", {}, False),
    "unhandled_error": ("not_loaded", {"a": "passed"}, evidence.COMMAND),
    "crash": ("not_finished", {}, False),
}


class Inverted(unittest.TestCase):
    """A test that has to fail is called passed by both runners. It proves nothing about a change."""

    def test_which_tests_count_as_skipped(self) -> None:
        tests = {"adds": "passed", "d other": "passed", "bad": "failed"}
        for source, skipped in (
            ("test('adds', () => {})", set()),
            ("test('failing requests fail', () => {})", set()),
            ("test.fails('adds', () => {})", {"adds"}),
            ('it.failing(\n  "other", () => {})', {"d other"}),
            ("test('adds', {fails: true}, () => {})", {"adds", "d other"}),
            ("test.failing.each([1])('adds', () => {})", {"adds", "d other"}),
            ("const no = test.fails\nno('adds', () => {})", {"adds", "d other"}),
            ("test.fails(`a${x}`, () => {})", {"adds", "d other"}),
        ):
            with self.subTest(source):
                found = jest.without_inverted({"tests": tests}, source)["tests"]
                self.assertEqual({name for name, state in found.items() if state == "skipped"}, skipped)
                self.assertEqual(found["bad"], "failed")

    def test_a_change_that_breaks_what_it_says_it_repairs(self) -> None:
        def side(state: str) -> dict:
            found = {"ran": 1, "failed": [], "tests": {"adds": state}}
            return jest.as_run(jest.without_inverted(found, "it.fails('adds')"))

        row = evidence.compare("it.test.ts", side("failed"), side("passed"), side("passed"))
        self.assertEqual((row["evidence"], row["proven_by"]), ("none", []))


class Vitest(unittest.TestCase):
    TARGET = {"test_format": "vitest", "test_command": VITEST}

    def same(self, run: dict, name: str) -> None:
        state, tests, hook = IN_VITEST[name]
        self.assertEqual((run["state"], run["tests"]), (state, tests))
        failed = {test for test, found in tests.items() if found == "failed"} | (
            {jest.HOOKS if hook is True else hook} if hook else set()
        )
        self.assertEqual(run["failed"], failed if state == "ran" or hook else None)

    def test_what_vitest_reported(self) -> None:
        cases = recorded("vitest-5.1.2")
        self.assertEqual(cases.keys(), IN_VITEST.keys())
        for name, case in cases.items():
            with self.subTest(name):
                self.same(played(case, self.TARGET, "it.test.ts"), name)

    @unittest.skipUnless(NODE_PROJECT, "VITEST_PROJECT names no folder")
    def test_the_vitest_that_is_here_reports_the_same(self) -> None:
        for name, case in recorded("vitest-5.1.2").items():
            with self.subTest(name), tempfile.TemporaryDirectory(dir=NODE_PROJECT) as folder:
                repo = Path(folder)
                (repo / "package.json").write_text("{}")
                (repo / "node_modules").symlink_to(Path(NODE_PROJECT).resolve() / "node_modules")
                (repo / "it.test.ts").write_text(case["source"])
                self.same(verify.run_module(None, "it.test.ts", repo, self.TARGET, 60, True), name)

    def test_only_the_module_that_was_asked_for_counts(self) -> None:
        def file(name: str, status: str) -> dict:
            rows = [{"fullName": name, "ancestorTitles": [], "status": status}]
            return {"name": f"/repo/{name}", "status": status, "message": "", "assertionResults": rows}

        rows = [file("other/it.test.ts", "failed"), file("it.test.ts", "passed")]
        report = json.dumps({"testResults": rows, "numFailedTestSuites": 1})
        self.assertEqual(played({"exit": 1, "report": report}, self.TARGET, "it.test.ts")["broken"], [evidence.COMMAND])
        run = played({"exit": 1, "report": report}, self.TARGET, "other/it.test.ts")
        self.assertEqual((run["state"], run["failed"]), ("ran", {"other/it.test.ts"}))
        self.assertEqual(played({"exit": 0, "report": report}, self.TARGET, "t.test.ts")["state"], "not_finished")


class Settings(unittest.TestCase):
    def test_what_a_target_with_pytest_has_to_say(self) -> None:
        good = json.loads((common.ROOT / "docs/target-template.json").read_text())
        good |= {"test_format": "pytest", "test_command": PYTEST, "review_test_name": "test_r_{number}.py"}
        self.assertEqual(common.wrong_settings(good), [])
        for change, word in (
            ({"test_command": ["pytest", "{path}"]}, "{report}"),
            ({"test_command": ["pytest", "{report}"]}, "{path}"),
            ({"test_cwd": None}, "test_cwd"),
            ({"review_test_name": None}, "review_test_name"),
            ({"review_test_name": "test_r.py"}, "{number}"),
            ({"test_format": "unittest"}, "runs pytest, so `test_format` has to be pytest"),
            ({"test_format": ["pytest"]}, "is not supported"),
        ):
            with self.subTest(word):
                self.assertIn(word, " ".join(common.wrong_settings(good | change)))


OLD, NEW, HALF = (f"def add(a, b):\n    return {sum_}\n" for sum_ in ("a - b", "a + b", "a + b if a < 2 else 0"))
HEAD = "import pytest\nfrom calc import add\n\n\n"
PROOF = "def test_add():\n    assert add(1, 2) == 3\n"
FINE = "\n\ndef test_zero(zero):\n    assert add(0, zero) == 0\n"
MODULE = "ext/tests/test_calc.py"


@unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest is not installed here")
class WithPytest(Repo):
    """The whole way with the real runner, in the jail where there is one."""

    def setUp(self) -> None:
        super().setUp()
        self.target |= {"test_format": "pytest", "test_command": PYTEST, "review_test_name": "test_review_{number}.py"}
        conftest = "import pytest\n\n\n@pytest.fixture\ndef zero():\n    return 0\n"
        old = "from calc import add\n\n\ndef test_wrong():\n    assert add(3, 1) == 2\n"
        for name, text in {"ext/calc.py": OLD, "ext/tests/conftest.py": conftest, "ext/tests/test_old.py": old}.items():
            (self.repo / name).write_text(text)
        (self.repo / "AGENTS.md").write_text("x")
        sh(self.repo, "add", "-A")
        sh(self.repo, "commit", "-qm", "more")
        jail = mock.patch.dict("os.environ", {"FACTORY_JAIL": str(int(bool(JAIL))), "PYTHONDONTWRITEBYTECODE": "1"})
        jail.start()
        self.addCleanup(jail.stop)

    def test_the_target_is_ready(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_target.failures(self.repo, self.target), [])

    def test_the_proof_and_the_suite(self) -> None:
        found = self.verified({"ext/calc.py": NEW, MODULE: HEAD + PROOF + FINE})
        self.assertEqual((found["ok"], found["evidence"]), (True, "failed_before"), found)
        self.assertEqual(found["proof"][0]["proven_by"], ["tests.test_calc.test_add"])
        self.assertGreater(found["strength"]["tried"], 0)
        whole = verify.both_suites(self.repo, self.target, 60)
        self.assertEqual(whole["fails_now"], ["ext/tests/test_old.py: test_wrong"])

    def test_no_proof(self) -> None:
        skips = "def test_s():\n    if add(1, 2) == 3:\n        pytest.skip()\n    assert False\n"
        for name, code, text, evidence_ in (
            ("a wrong change", HALF, HEAD + PROOF + "\n\ndef test_b():\n    assert add(2, 2) == 4\n", "failed_before"),
            ("a test that passed before", NEW, HEAD + FINE, "none"),
            ("a skip", NEW, HEAD + skips + FINE, "none"),
            ("a module that does not load", NEW, "import nothing_here\n" + HEAD + PROOF, "none"),
        ):
            with self.subTest(name):
                found = self.verified({"ext/calc.py": code, MODULE: text})
                self.assertEqual((found["ok"], found["evidence"]), (False, evidence_), found)
                sh(self.repo, "reset", "-q", "--hard")

    def test_a_new_function_and_a_fixture_that_needs_it_are_weaker_evidence(self) -> None:
        needs = "import pytest\nimport calc\n\n\n@pytest.fixture\ndef two():\n    return calc.twice(1)\n\n\n"
        for name, text in (
            ("import", "from calc import twice\n\n\ndef test_t():\n    assert twice(1) == 2\n"),
            ("fixture", needs + "def test_t(two):\n    assert two == 2\n"),
        ):
            with self.subTest(name):
                found = self.verified({"ext/calc.py": NEW + "\n\ndef twice(a):\n    return 2 * a\n", MODULE: text})
                self.assertEqual((found["ok"], found["evidence"]), (True, "not_loaded_before"), found)
                sh(self.repo, "reset", "-q", "--hard")

    def test_the_test_of_a_reviewer(self) -> None:
        source = HEAD + "def test_two():\n    assert add(2, 2) == 4\n"
        for code, text, state in (
            (HALF, source + FINE, "shown"),
            (NEW, source + FINE, "gone"),
            (HALF, source, "unclear"),
            (HALF, source + FINE + "\n\ndef test_x(no_such_fixture):\n    pass\n", "unclear"),
        ):
            with self.subTest(state):
                patch = self.patch({"ext/calc.py": code, MODULE: HEAD + PROOF})
                with contextlib.redirect_stdout(io.StringIO()):
                    row = prove.prove(patch, {"findings": [FOUND | {"test": text}]}, self.repo, self.target)[0]
                self.assertEqual(row["state"], state, row)
                sh(self.repo, "reset", "-q", "--hard")
                sh(self.repo, "clean", "-qfd")


if __name__ == "__main__":
    unittest.main()
