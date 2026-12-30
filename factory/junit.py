"""The JUnit report pytest writes to a file, read into the form of jest.py.

A target chooses this with "test_format": "pytest". Its "test_command" must hold {path}, the module as seen from
"test_cwd", and {report}, the file for the report: ["python", "-B", "-m", "pytest", "--junitxml={report}", "{path}"].

pytest calls it a failure when a test itself fails, and an error when a fixture does, before or after the test. Such a
test is in "broken" and not in "tests": what a fixture did says nothing about the test.
"""

from __future__ import annotations

from typing import Any
from xml.etree import ElementTree

NOT_LOADED = "it could not be loaded"
NOT_ENDED = "it did not run to its end"
WORST = ("failure", "error", "skipped", "passed")


def outcome(text: str) -> dict[str, Any]:
    """{ran, failed, passed, tests, broken, groups} of one module, or {error} when it did not run as a test module."""
    if "<!DOCTYPE" in text:  # it could define text that grows without end, and pytest never writes one
        raise ValueError("a report has no document type")
    try:
        cases = list(ElementTree.fromstring(text).iter("testcase"))
    except ElementTree.ParseError as error:
        raise ValueError(str(error)) from error
    found: dict[str, str] = {}
    groups = []
    for case in cases:
        if not case.get("name"):  # what pytest writes for the test in which it was stopped
            return {"error": NOT_ENDED}
        name = f"{case.get('classname', '')}.{case.get('name')}".removeprefix(".")
        said = {(part.tag, part.get("message")) for part in case}
        if ("error", "internal error") in said:
            return {"error": NOT_ENDED}
        if ("error", "collection failure") in said:
            return {"error": NOT_LOADED}
        if ("skipped", "collection skipped") in said:
            groups.append(name)
            continue
        # A test that fails and then has a fixture that fails is there twice. Of two with one name the worse counts.
        states = [tag for tag, _ in said if tag in WORST] + [found.get(name, "passed")]
        found[name] = min(states, key=WORST.index)
    failed = sorted(name for name, state in found.items() if state == "failure")
    passed = list(found.values()).count("passed")
    return {
        "ran": passed + len(failed),
        "failed": failed,
        "passed": passed,
        "tests": {n: "failed" if s == "failure" else s for n, s in found.items() if s != "error"},
        "broken": sorted(name for name, state in found.items() if state == "error"),
        "groups": groups,
    }
