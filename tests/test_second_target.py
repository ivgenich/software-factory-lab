"""A target of another kind: Jest in a monorepo, a fixed base branch, settings in the target itself. No AI."""

from __future__ import annotations

import contextlib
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

from factory import jest, prove, report, verify  # noqa: E402
from factory.common import load_target, wrong_settings  # noqa: E402

# Stands in for Jest: each line "add(1, 2) == 3" of a test module is one test. Its report has the form of Jest's.
JEST = """
import json, pathlib, sys
path, out = pathlib.Path(sys.argv[1]), sys.argv[2]
code = pathlib.Path("src/calc.ts").read_text()
rows, status, message = [], "passed", ""
for text in path.read_text().splitlines():
    if text.startswith("import"):
        status, message = "failed", "Test suite failed to run"
        break
    good = eval(text, {"add": eval(code)})
    rows.append({"fullName": text, "status": "passed" if good else "failed"})
    status = status if good else "failed"
if not rows and not message:
    status, message = "failed", "Your test suite must contain at least one test."
suite = {"status": status, "message": message, "assertionResults": rows}
pathlib.Path(out).write_text(json.dumps({"testResults": [suite]}))
sys.exit(status == "failed")
"""
OLD, NEW = "lambda a, b: a - b\n", "lambda a, b: a + b\n"
HALF = "lambda a, b: a + b if a < 2 else 0\n"
CODE, SPEC = "services/one/src/calc.ts", "services/one/src/__tests__/calc.spec.ts"


class JestTarget(Repo):
    def setUp(self) -> None:
        super().setUp()
        (self.tmp / "jest.py").write_text(JEST)
        self.target = {
            "test_format": "jest",
            "test_command": [sys.executable, str(self.tmp / "jest.py"), "{path}", "{report}"],
            "test_paths": ["services/*/src/*.spec.ts"],
            "code_suffixes": [".ts"],
            "review_test_name": "review-finding-{number}.spec.ts",
            "forbidden_paths": ["infra/**"],
            "allowed_exceptions": [],
            "max_files": 10,
            "max_changed_lines": 600,
            "checks": [],
        }
        self.commit({"services/one/package.json": "{}", CODE: OLD})

    def stage(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        sh(self.repo, "add", "-A")

    def commit(self, files: dict[str, str]) -> None:
        self.stage(files)
        sh(self.repo, "commit", "-qm", "more")

    def test_the_proof(self) -> None:
        found = self.verified({CODE: NEW, SPEC: "add(1, 2) == 3\n"})
        self.assertTrue(found["ok"], found)
        self.assertEqual(found["proof"][0]["module"], SPEC)
        self.assertIn("only knows Python", report.strength(found["strength"])[0])

    def test_the_state_of_each_test(self) -> None:
        old = "add(1, 2) == -1\n"
        self.commit({SPEC: old + "add(3, 0) == 3\n"})
        found = self.verified({CODE: NEW, SPEC: "add(1, 2) == 3\nadd(3, 0) == 3\n"})
        row = found["proof"][0]
        self.assertEqual((found["evidence"], row["proven_by"]), ("failed_before", ["add(1, 2) == 3"]))
        self.assertEqual(
            [(t["old_code"], t["new_code"]) for t in row["tests"]], [("failed", "passed"), ("passed",) * 2]
        )
        self.assertEqual(found["removed_tests"], ["calc.spec.ts: add(1, 2) == -1"])

    def test_the_whole_suite_of_every_package(self) -> None:
        two = "services/two/src/calc.spec.ts"
        self.target["test_paths"] = ["services/*.spec.ts"]
        self.commit({"services/two/package.json": "{}", "services/two/src/calc.ts": OLD, two: "add(2, 2) == 5\n"})
        self.commit({"services/one/src/old.spec.ts": "add(3, 1) == 2\nadd(3, 0) == 3\n"})
        self.assertTrue(self.verified({CODE: NEW, SPEC: "add(1, 2) == 3\n"})["ok"])
        found = verify.both_suites(self.repo, self.target, 60)
        self.assertEqual(found["fails_now"], ["services/one/src/old.spec.ts: add(3, 1) == 2"])
        self.assertEqual(found["failed_already"], [f"{two}: add(2, 2) == 5"])
        self.assertEqual((found["old_code"]["modules"], found["new_code"]["modules"]), (2, 3))

    @unittest.skipUnless(JAIL, "bubblewrap does not run here")
    def test_the_proof_inside_the_jail_with_a_build(self) -> None:
        """The report and what a build wrote stay in the copy: the module, the checks and nothing else see them."""
        self.commit({"jest.py": JEST, ".gitignore": "built\n"})
        self.target["test_command"][1] = str(self.repo / "jest.py")
        self.target["test_build"] = [["sh", "-c", "cp services/one/src/calc.ts built"]]
        self.target["checks"] = [["grep", "-q", "a + b", "built"]]
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}):
            found = self.verified({CODE: NEW, SPEC: "add(1, 2) == 3\n"})
            self.assertTrue(found["ok"], found)
            sh(self.repo, "reset", "-q", "--hard")
            self.assertEqual(self.proved("add(0, 0) == 0\nadd(2, 2) == 4\n", HALF)["state"], "shown")
        self.assertEqual(list(self.repo.glob("built")) + list(self.repo.glob(".factory-report-*")), [])

    def test_no_proof_and_a_wrong_change(self) -> None:
        self.assertFalse(self.verified({CODE: NEW, SPEC: "add(0, 0) == 0\n"})["ok"])
        self.assertFalse(self.verified({CODE: HALF, SPEC: "add(2, 2) == 4\n"})["ok"])

    def test_a_module_that_does_not_load_or_has_no_test_never_passes(self) -> None:
        for spec in ("import x\n", ""):
            with self.subTest(spec):
                self.assertFalse(self.verified({CODE: NEW, SPEC: spec + "\n" * (not spec)})["ok"])

    def test_code_that_does_not_compile_never_passes(self) -> None:
        self.target["test_build"] = [[sys.executable, "-c", "raise SystemExit(1)"]]
        self.assertFalse(self.verified({CODE: NEW, SPEC: "add(1, 2) == 3\n"})["ok"])

    def test_a_removed_test_is_named(self) -> None:
        old = "it('adds', () => {});\nit('stays', () => {});\n"
        self.commit({SPEC: old})
        self.stage({SPEC: old.replace("it('adds', () => {});\n", "")})
        self.assertEqual(verify.rewritten([SPEC], self.repo), (["calc.spec.ts: adds"], []))

    def proved(self, source: str, code: str) -> dict:
        patch = self.patch({CODE: code, SPEC: "add(1, 2) == 3\n"})
        with contextlib.redirect_stdout(io.StringIO()):
            return prove.prove(patch, {"findings": [FOUND | {"test": source}]}, self.repo, self.target)[0]

    def test_the_reviewers_test_goes_beside_the_changed_one(self) -> None:
        source = "add(0, 0) == 0\nadd(2, 2) == 4\n"
        self.assertEqual(self.proved(source, HALF)["state"], "shown")
        self.assertTrue((self.repo / "services/one/src/__tests__/review-finding-1.spec.ts").exists())

    def test_a_repair_and_a_broken_test(self) -> None:
        self.assertEqual(self.proved("add(0, 0) == 0\nadd(2, 2) == 4\n", NEW)["state"], "gone")
        self.assertIn("could not be loaded", jest.outcome(self.suite("failed", "Cannot find module"))["error"])

    @staticmethod
    def suite(status: str, message: str = "") -> dict:
        return {"testResults": [{"status": status, "message": message, "assertionResults": []}]}

    def test_the_settings_of_a_target_may_never_be_part_of_a_change(self) -> None:
        self.assertIn("may not be changed", self.problems({".factory/one.json": "{}", SPEC: "add(1, 2) == 3\n"}))


class Settings(unittest.TestCase):
    def test_settings_in_the_target_itself(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"TARGET_DIR": folder}):
            settings = json.loads((Path(__file__).parent.parent / "docs/target-template.json").read_text())
            settings |= {
                "node": "22",
                "test_format": "jest",
                "code_suffixes": [".ts"],
                "review_test_name": "r-{number}.spec.ts",
            }
            settings |= {
                "repo": "me/one",
                "test_paths": ["src/*.spec.ts"],
                "test_command": ["jest", "{path}", "{report}"],
            }
            del settings["test_cwd"]
            (Path(folder) / "one.json").write_text(json.dumps(settings))
            (Path(folder) / "one.md").write_text("notes")
            self.assertEqual(load_target("one")["repo"], "me/one")
            self.assertIn("{report}", " ".join(wrong_settings(settings | {"test_command": ["jest", "{path}"]})))
        with mock.patch.dict(os.environ, {"TARGET_DIR": ""}):
            self.assertIn("coach", load_target("coach-mcp-for-garmin")["repo"])


if __name__ == "__main__":
    unittest.main()
