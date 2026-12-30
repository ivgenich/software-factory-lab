"""Test modules of a target whose runner writes a report to a file: run one, and read what Jest or Vitest reports.

A target chooses this with "test_format": "jest". Its "test_command" may hold {path}, the module as seen from its own
package, and must hold {report}, the file for the report. It runs in the package of the module: the nearest folder above
it with a package.json, so one command serves a whole monorepo.

"vitest" is the same, with a few answers of its own. pytest runs this way too, but in "test_cwd", and junit.py reads its
report.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from factory import junit
from factory.evidence import COMMAND
from factory.junit import NOT_ENDED, NOT_LOADED

HOOKS = "beforeAll or afterAll"  # as the name of what failed: a report says that one did, not which one
# What stands in the report of a module without a test. Jest and Vitest call such a module failed, too.
EMPTY = re.compile(r"must contain at least one test|^No test suite found in file |^No test found in suite ")


# A test that passes because it fails, and its title when it is plain text. The reports call it passed.
INVERTED = re.compile(r"""\.(?:fails|failing)\b(?:\(\s*(['"`])(.*?)\1)?|\bfails\s*:\s*true""")


def used(target: dict[str, Any]) -> bool:
    """Whether the target's runner writes a report. Of unittest the factory reads what it prints."""
    return target.get("test_format", "unittest") != "unittest"


def package(module: str, repo: Path) -> Path:
    for folder in (repo / module).parents:
        if (folder / "package.json").exists() or folder == repo:
            return folder
    raise ValueError(f"{module} is outside the repository")


def vitest_hook(report: dict[str, Any]) -> bool:
    """Whether a hook failed outside the tests. Vitest then counts a "describe" as failed that has no failed test."""
    failed = set()
    for suite in report["testResults"]:
        titles = [test["ancestorTitles"] for test in suite["assertionResults"] if test["status"] == "failed"]
        failed |= {(suite["name"], *names[:end]) for names in titles for end in range(len(names) + 1)}
    return report["numFailedTestSuites"] > len(failed)


def outcome(report: dict[str, Any], module: str = "", vitest: bool = False) -> dict[str, Any]:
    """{ran, failed, passed, tests, broken} of one module, or {error} when it did not run as a test module.

    MODULE is its full path: Vitest also runs a module whose path only contains {path}.
    """
    suites = [suite for suite in report.get("testResults") or [] if suite.get("name", module) == module]
    if len(suites) != 1:
        return {"error": NOT_ENDED}
    tests = suites[0]["assertionResults"]
    if vitest and any(test["status"] == "pending" for test in tests):  # Vitest's word for a test without a result
        return {"error": NOT_ENDED}
    failed = {test["fullName"] for test in tests if test["status"] == "failed"}
    if suites[0]["status"] == "failed" and not failed:
        empty = EMPTY.search(suites[0].get("message", ""))
        return {"ran": 0, "failed": [], "passed": 0} if empty else {"error": NOT_LOADED}
    # Beside a failed test this heading stands for a hook, and no test says that it failed.
    said = re.search(r"^\s*● Test suite failed to run$", suites[0].get("message", ""), re.MULTILINE)
    passed = sum(test["status"] == "passed" for test in tests)
    return {
        "ran": passed + sum(test["status"] == "failed" for test in tests),
        "failed": sorted(failed),
        "passed": passed,
        "tests": states(tests),
        "broken": [HOOKS] if failed and (vitest_hook(report) if vitest else said) else [],
    }


def states(tests: list[dict[str, Any]]) -> dict[str, str]:
    """The state of each test by its full name. Of two with one name the worse counts."""
    found: dict[str, str] = {}
    for test in tests:
        state = test["status"] if test["status"] in ("passed", "failed") else "skipped"
        found[test["fullName"]] = min(
            state, found.get(test["fullName"], state), key=("failed", "skipped", "passed").index
        )
    return found


def source(module: Path) -> str:
    return module.read_text("utf-8", "replace") if module.is_file() else ""


def without_inverted(found: dict[str, Any], text: str) -> dict[str, Any]:
    """The outcome, where an expected failure counts as skipped: nobody would hear that it fails.

    When the text does not say which tests these are, no test of the module counts as passed.
    """
    titles = [match[2] for match in INVERTED.finditer(text)]
    plain = all(title and "\\" not in title and "${" not in title for title in titles)
    tests = {
        name: "skipped"
        if state == "passed" and titles and (not plain or any(name.endswith(title) for title in titles))
        else state
        for name, state in found.get("tests", {}).items()
    }
    return found | {"tests": tests} if tests else found


def as_run(found: dict[str, Any]) -> dict[str, Any]:
    """An outcome in the form of evidence.py."""
    run: dict[str, Any] = {"state": "ran", "failed": None, "unnamed": 0, "hidden": 0}
    run |= {"tests": found.get("tests", {}), "groups": found.get("groups", [])}
    if error := found.get("error"):
        return run | {"state": "not_loaded" if error == NOT_LOADED else "not_finished"}
    if broken := found.get("broken"):
        return run | {"state": "not_loaded", "failed": {*found["failed"], *broken}, "broken": broken}
    if found["ran"]:
        return run | {"failed": set(found["failed"])}
    return run | (
        {"failed": set(), "idle": True} if run["tests"] or run["groups"] else {"state": "no_tests"}
    )  # all of them skipped


def run(
    module: str,
    repo: Path,
    target: dict[str, Any],
    start: Callable[[list[str], Path], tuple[bool, str]],
    read: Callable[[str], str],
) -> tuple[dict[str, Any], str]:
    """The outcome of one module, and what the command printed. START runs a command in a folder.

    READ returns a file the command wrote at the top of the checkout, by its name: the jail of verify.py runs in a copy.
    """
    form = target["test_format"]
    folder = repo / target["test_cwd"] if form == "pytest" else package(module, repo)
    path = (repo / module).relative_to(folder, walk_up=True).as_posix()
    name = f".factory-report-{uuid.uuid4().hex}.json"
    report = repo.resolve() / name
    command = [part.replace("{path}", path).replace("{report}", str(report)) for part in target["test_command"]]
    passed, output = start(command, folder)
    try:
        text, full = read(name), str(repo.resolve() / module)
        found = junit.outcome(text) if form == "pytest" else outcome(json.loads(text), full, form == "vitest")
        if form != "pytest":
            found = without_inverted(found, source(repo / module))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        found = {"error": NOT_ENDED}
    finally:
        report.unlink(missing_ok=True)
    if not passed and not found.get("failed") and not found.get("broken") and found.get("ran"):
        found |= {"broken": [COMMAND]}
    return found, output
