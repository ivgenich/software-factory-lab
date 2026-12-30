"""The settings that new_target.py writes for small projects of each kind. Nothing of them runs."""

from __future__ import annotations

import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from factory import check_target, common, gate, new_target  # noqa: E402

RUFF_CI = "jobs:\n  lint:\n    steps:\n      - run: uv run ruff check --fix --output-format=github .\n"


class NewTarget(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve() / "repo"
        self.repo.mkdir()
        self.sh("init", "-q", "-b", "main")
        self.sh("remote", "add", "origin", "https://github.com/me/my.app.git")

    def sh(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def put(self, files: dict[str, object]) -> None:
        for name, text in ({"AGENTS.md": "x"} | files).items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text if isinstance(text, str) else json.dumps(text))
        self.sh("add", ".")

    def found(self, files: dict[str, object]) -> tuple[dict, str]:
        self.put(files)
        settings, look = new_target.detect(new_target.Repo(self.repo), "me/app", "me", "main")
        self.assertEqual(common.wrong_settings(settings), [])
        return settings, " ".join(look)

    def main(self, *argv: str) -> str:
        out = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["x", "--repo", str(self.repo), *argv]),
            mock.patch.dict("os.environ", {"TARGET_DIR": str(self.repo.parent / "targets"), "GITHUB_ACTIONS": ""}),
            contextlib.redirect_stdout(out),
        ):
            new_target.main()
        return out.getvalue()

    def test_pytest_with_extras_and_the_linter_of_the_workflows(self) -> None:
        got, look = self.found(
            {
                "pyproject.toml": '[build-system]\nrequires = []\n[project]\nrequires-python = ">=3.10,<3.13"\n'
                "[project.optional-dependencies]\ntest = ['pytest']\ndocs = []\n",
                "tests/test_a.py": "def test_a(): pass\n",
                "tests/unit/test_b.py": "",
                ".github/workflows/ci.yml": RUFF_CI + "      - run: pip install ruff==0.9.1\n",
            }
        )
        self.assertEqual((got["test_format"], got["python"]), ("pytest", "3.12"))
        self.assertEqual(got["test_paths"], ["tests/*/test_*.py", "tests/test_*.py"])
        pip = ["python", "-m", "pip", "install", "--quiet"]
        self.assertEqual(got["setup"], [[*pip, "-e", ".[test]", "pytest", "ruff==0.9.1"]])
        self.assertEqual(got["checks"], [["ruff", "check", "."]])
        self.assertEqual(look, "")

    def test_unittest_in_a_folder_with_and_without_a_package(self) -> None:
        test = "import unittest\nclass A(unittest.TestCase):\n    def test_a(self): pass\n"
        got, _ = self.found({"app/requirements.txt": "", "app/tests/test_a.py": test})
        self.assertNotIn("test_format", got)
        self.assertEqual((got["test_cwd"], got["test_paths"]), ("app", ["app/tests/test_*.py"]))
        self.assertEqual(got["test_command"][5:], ["-s", "tests", "-t", "tests", "-p", "{name}"])
        got, _ = self.found({"app/tests/__init__.py": ""})
        self.assertEqual(got["test_command"][5:9], ["-s", "tests", "-t", "."])

    def test_hashed_requirements_get_a_command_of_their_own(self) -> None:
        got, _ = self.found(
            {
                "config/core.txt": "a==1 --hash=sha256:0\n",
                "tests/test_a.py": "import pytest\n",
                ".github/workflows/ci.yml": "- run: pip install -r config/core.txt\n",
            }
        )
        self.assertEqual([c[5:] for c in got["setup"]], [["-r", "config/core.txt"], ["pytest"]])

    def test_uv(self) -> None:
        got, _ = self.found(
            {
                "pyproject.toml": "[project]\nname='a'\n[dependency-groups]\ndev = ['pytest']\n",
                "uv.lock": "",
                "tests/test_a.py": "",
            }
        )
        self.assertIn("uv export --frozen --quiet --no-hashes --group dev >", got["setup"][1][2])

    def test_jest_and_vitest(self) -> None:
        package = {"devDependencies": {"jest": "1"}, "scripts": {"typecheck": "tsc"}, "engines": {"node": ">=20"}}
        got, _ = self.found({"package.json": package, "package-lock.json": {}, "src/a.test.ts": "", "src/a.ts": ""})
        self.assertEqual((got["test_format"], got["node"]), ("jest", "24"))
        self.assertEqual((got["test_paths"], got["code_suffixes"]), (["src/*.test.ts"], [".ts"]))
        self.assertEqual(got["review_test_name"], "review-finding-{number}.test.ts")
        self.assertEqual(got["setup"], [["env", "HUSKY=0", "npm", "ci", "--no-fund", "--no-audit"]])
        self.assertEqual(got["checks"], [["npm", "run", "typecheck"]])
        package = {"devDependencies": {"vitest": "1"}, "packageManager": "pnpm@10.1.0+sha512.ab"}
        got, look = self.found(
            {"package.json": package, "pnpm-lock.yaml": "", ".nvmrc": "v22\n", "src/e2e/b.test.ts": ""}
        )
        self.assertEqual((got["test_format"], got["node"]), ("vitest", "22"))
        self.assertIn(' pnpm@10.1.0 && pnpm install --frozen-lockfile --store-dir "$at/', got["setup"][0][-1])
        self.assertFalse(gate.matches("src/e2e/b.test.ts", got["test_paths"]) and "left out" not in look)

    def test_a_package_manager_it_does_not_know_is_said(self) -> None:
        package = {"devDependencies": {"vitest": "1"}, "scripts": {"typecheck": "tsc"}}
        files = {"package.json": package, "pnpm-lock.yaml": "", "src/a.test.ts": ""}
        plain, look = self.found(files)
        self.assertEqual(look, "")
        for known in ("npm@11.0.0", "pnpm@10", "yarn@4.1.0", "pnpm", "yarn@https://example.com/yarn.js", "", None):
            with self.subTest(known):
                self.assertEqual(self.found(files | {"package.json": package | {"packageManager": known}})[1], "")
        for named, name in (("nub@0.11.6", "nub"), ("@me/nub@1", "@me/nub"), ("pnpmx@1", "pnpmx"), ("n`\nub@1", "nub")):
            with self.subTest(named):
                got, look = self.found(files | {"package.json": package | {"packageManager": named}})
                self.assertEqual(got, plain)
                self.assertIn(f"names the package manager `{name}`, which the factory does not know", look)
                self.assertIn("`setup` may need a change", look)
        said = self.main()
        self.assertIn("`nub`", said.partition("\nPlease look at:\n")[2])
        self.assertTrue((self.repo.parent / "targets/my-app.json").is_file())

    def test_what_decides_about_a_change_is_protected(self) -> None:
        got, look = self.found({"AGENTS.md": "x", "Makefile": "", "sub/mypy.ini": "", "tests/test_a.py": ""})
        for name in ("Makefile", "sub/mypy.ini", "AGENTS.md", "package.json"):
            self.assertTrue(gate.matches(name, got["forbidden_paths"]), name)

    def test_the_readme_when_there_are_no_rules(self) -> None:
        self.put({"README.md": "x", "tests/test_a.py": ""})
        self.sh("rm", "-q", "-f", "AGENTS.md")
        got, look = new_target.detect(new_target.Repo(self.repo), "me/app", "me", "main")
        self.assertEqual(got["rules_file"], "README.md")
        self.assertIn("There is no AGENTS.md", look[0])
        self.assertTrue(gate.matches("README.md", got["forbidden_paths"]))

    def test_what_it_cannot_do_is_said(self) -> None:
        for files, word in (
            ({}, "No tests were found"),
            ({"tests/test_a.py": "", "pyproject.toml": "[project]\nrequires-python = '<3.12'"}, "needs 3.12"),
        ):
            with self.subTest(word):
                self.put(files)
                with self.assertRaisesRegex(SystemExit, word):
                    self.main()
        self.sh("rm", "-q", "-f", "tests/test_a.py")
        self.put({"package.json": {"devDependencies": {"mocha": "1"}}, "a.test.js": ""})
        with self.assertRaisesRegex(SystemExit, "neither Jest nor Vitest"):
            self.main()

    def test_a_link_is_never_read(self) -> None:
        (self.repo.parent / "secret").write_text("[project]\nrequires-python = '==3.12.*'\n")
        (self.repo / "pyproject.toml").symlink_to("../secret")
        got, _ = self.found({"tests/test_a.py": ""})
        self.assertEqual(got["python"], "3.13")

    def test_it_writes_once_and_the_name_can_be_used(self) -> None:
        self.put({"tests/test_a.py": ""})
        said = self.main()
        folder = self.repo.parent / "targets"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["my-app.json", "my-app.md"])
        self.assertIn("start `Check target` with my-app", said)
        with mock.patch.dict("os.environ", {"TARGET_DIR": str(folder)}):
            got = common.load_target("my-app")
        self.assertEqual((got["repo"], got["owner"]), ("me/my.app", "me"))
        with self.assertRaisesRegex(SystemExit, "is already there"):
            self.main()

    def test_inside_the_target_with_its_workflow(self) -> None:
        self.put({"tests/test_a.py": ""})
        self.main("--inside", "--owner", "her")
        self.assertEqual(json.loads((self.repo / ".factory/project.json").read_text())["owner"], "her")
        text = (self.repo / ".github/workflows/software-factory.yml").read_text()
        self.assertEqual(len(re.findall(r"\.yml@[0-9a-f]{40}\n", text)), 2)
        self.assertNotIn("COMMIT", text)

    def test_versions(self) -> None:
        for wanted, version in ((">=3.9", "3.13"), (">=3.14", "3.14"), ("^3.8", "3.13"), ("==3.12.*", "3.12")):
            self.assertEqual(new_target.python_version(wanted), version)
        self.assertIsNone(new_target.python_version(">=3.8,<3.12"))

    def test_the_check_tries_one_module_of_each_folder_first(self) -> None:
        self.assertEqual(check_target.spread(["a/1", "a/2", "b/1", "c/1", "b/2"]), ["a/1", "b/1", "c/1", "a/2", "b/2"])

    def test_only_one_job_of_the_first_start_can_write(self) -> None:
        text = (common.ROOT / ".github/workflows/start.yml").read_text()
        writer = text.partition("\n  propose:\n")[2].partition("\n  check:\n")[0]
        self.assertEqual((len(re.findall(r"^ +[\w-]+: write$", text, re.M)), writer.count("contents: write")), (1, 1))
        self.assertNotIn("factory.", writer)
        self.assertNotIn("secrets", text)


if __name__ == "__main__":
    unittest.main()
