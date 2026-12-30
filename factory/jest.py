"""Test modules of a target that uses Jest: run one, and read the report Jest writes to a file.

A target chooses this with "test_format": "jest". Its "test_command" may hold {path}, the module as seen from its own
package, and must hold {report}, the file for the report. It runs in the package of the module: the nearest folder above
it with a package.json, so one command serves a whole monorepo.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

NOT_LOADED = "it could not be loaded"


def package(module: str, repo: Path) -> Path:
    for folder in (repo / module).parents:
        if (folder / "package.json").exists() or folder == repo:
            return folder
    raise ValueError(f"{module} is outside the repository")


def outcome(report: dict[str, Any]) -> dict[str, Any]:
    """{ran, failed, passed, tests} of one module, or {error} when it did not run as a test module."""
    suites = report.get("testResults") or []
    if len(suites) != 1:
        return {"error": "it did not run to its end"}
    tests = suites[0]["assertionResults"]
    failed = {test["fullName"] for test in tests if test["status"] == "failed"}
    if suites[0]["status"] == "failed" and not failed:
        # Jest calls a module without a test failed, too.
        empty = "must contain at least one test" in suites[0].get("message", "")
        return {"ran": 0, "failed": [], "passed": 0} if empty else {"error": NOT_LOADED}
    passed = sum(test["status"] == "passed" for test in tests)
    return {
        "ran": passed + sum(test["status"] == "failed" for test in tests),
        "failed": sorted(failed),
        "passed": passed,
        "tests": states(tests),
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


def as_run(found: dict[str, Any]) -> dict[str, Any]:
    """An outcome in the form of evidence.py."""
    error = found.get("error")
    state = (
        ("not_loaded" if error == NOT_LOADED else "not_finished") if error else "ran" if found["ran"] else "no_tests"
    )
    failed = set(found["failed"]) if state == "ran" else None
    return {"state": state, "failed": failed, "tests": found.get("tests", {}), "groups": [], "unnamed": 0, "hidden": 0}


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
    folder = package(module, repo)
    path = (repo / module).relative_to(folder).as_posix()
    name = f".factory-report-{uuid.uuid4().hex}.json"
    report = repo.resolve() / name
    command = [part.replace("{path}", path).replace("{report}", str(report)) for part in target["test_command"]]
    passed, output = start(command, folder)
    try:
        found = outcome(json.loads(read(name)))
    except (OSError, ValueError, KeyError, TypeError):
        found = {"error": "it did not run to its end"}
    finally:
        report.unlink(missing_ok=True)
    if not passed and not found.get("failed") and found.get("ran"):
        found = {"error": "its tests passed, but the command failed"}
    return found, output
