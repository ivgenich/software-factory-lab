"""What the changed tests say about a change: the state of each test, and what that is evidence of.

One run of a module is a dict:

- "state": "ran"; "not_loaded" (the module, or the set-up of a class in it, failed); "not_finished"; "no_tests".
- "failed": the names of the failures as the runner prints them, subtests apart; None when the run cannot be judged.
- "tests": each test by its full name, as "passed", "failed", "skipped" or "unknown". A test marked as an expected
  failure counts as skipped, for nobody hears of its failure, and so does one with a subtest that was skipped.
- "groups": classes and modules that were skipped whole, so their tests are not in "tests".
- "broken": tests of which only a fixture failed, when the runner tells them apart, or COMMAND. The state
  is "not_loaded" then. The tests are not in "tests": what a set-up did says nothing about the test.
- "unnamed" and "hidden": how many tests ran, and how many were skipped, without the output saying which.

Kinds of evidence, the strongest first:

- "failed_before": at least one test ran and failed on the old code, and the same test passed twice on the new code.
  That includes a test that fails there only because it uses something the change adds, say `calc.new()`.
- "not_loaded_before": no such test, but a module that could not be loaded on the old code has tests that pass now. A
  test that imports a function the change adds can do nothing else, so this is accepted. It is weaker: it shows that
  something new is there, not that a behaviour was wrong before.
- "not_finished_before": the same for a module that was stopped by the time limit or ended in the middle.
- "none".

None of them shows that the whole change is right. The tests run in the same process as the runner that reports on
them, so one that is written to deceive can print or write any result; this guards against mistakes, not against that.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

KINDS = ("failed_before", "not_loaded_before", "not_finished_before", "none")
FAILED = re.compile(r"^(?:FAIL|ERROR): (.+)$", re.MULTILINE)
RAN = re.compile(r"^Ran (\d+) tests? in ", re.MULTILINE)
# What `unittest -v` prints when a test starts, and in front of the details of a failure.
STARTED = re.compile(r"^([^\s()]+) \(([^\s()]+)\)(?=$| \.\.\. )", re.MULTILINE)
FAILURE = re.compile(r"^(?:FAIL|ERROR|UNEXPECTED SUCCESS): ([^\s()]+) \(([^\s()]+)\)", re.MULTILINE)
DETAILS = re.compile(r"^(?:={70}|-{70})$", re.MULTILINE)
SKIPPED = re.compile(r"(?:^| \.\.\. )(?:skipped ['\"]|expected failure$)", re.MULTILINE)
ENDED = re.compile(r"^(?:OK|FAILED)(?: \((.*)\))?$", re.MULTILINE)
SKIP_COUNT = re.compile(r"\b(?:skipped|expected failures)=(\d+)")
GROUPS = ("setUpClass", "setUpModule", "tearDownClass", "tearDownModule")
LOADER = "unittest.loader."
COMMAND = "the command itself, although its tests passed"  # in "broken", as the name of what failed
JEST_NAME = re.compile(r"""^\s*(?:it|test)(?:\.\w+)?\(\s*(?P<quote>['"`])(?P<name>.*?)(?P=quote)""", re.MULTILINE)


def is_test(name: str, full: str) -> bool:
    return full.endswith(f".{name}") and not full.startswith(LOADER)


def of_unittest(passed: bool, output: str) -> dict[str, Any]:
    """One run of a module, from what unittest printed. Without -v only the failures have names."""
    last = output.rstrip().rsplit("\n", 1)[-1]
    failed = set() if passed else (set(FAILED.findall(output)) or None) if last.startswith("FAILED (") else None
    run: dict[str, Any] = {"state": "ran", "failed": failed, "tests": {}, "groups": [], "unnamed": 0, "hidden": 0}
    count, ended = RAN.findall(output), ENDED.findall(output)
    if not count:
        return run | {"state": "not_finished"}
    failures = [match.groups() for match in FAILURE.finditer(output)]
    if any(name in GROUPS or full.startswith(f"{LOADER}_FailedTest") for name, full in failures):
        run["state"] = "not_loaded"
    elif last == "NO TESTS RAN":
        run["state"] = "no_tests"
    elif not passed and failed is None:
        run["state"] = "not_finished"
    started = list(STARTED.finditer(output))
    ends = [*(match.start() for match in started[1:]), len(output)]
    hidden = sum(map(int, SKIP_COUNT.findall(ended[-1]))) if ended else 0
    tests = run["tests"]
    for match, end in zip(started, ends, strict=False):
        name, full = match.groups()
        said = DETAILS.split(output[match.end() : end], maxsplit=1)[0]
        skips = len(SKIPPED.findall(said))
        hidden -= skips
        if is_test(name, full):
            state = "skipped" if skips else "passed" if re.search(r" \.\.\. ok$|^ok$", said, re.MULTILINE) else ""
            # One name can stand for two tests: the worse one counts.
            tests[full] = "skipped" if "skipped" in (state, tests.get(full)) else state or "unknown"
        elif skips:
            run["groups"].append(full.removeprefix(f"{LOADER}ModuleSkipped."))
    tests |= {full: "failed" for name, full in failures if is_test(name, full)}
    run["hidden"] = max(0, hidden)
    if not run["hidden"]:  # a test that logs can glue its words to the "ok", but every skip has been seen
        run["tests"] = {full: "passed" if state == "unknown" else state for full, state in tests.items()}
    run["unnamed"] = max(0, int(count[-1]) - len(tests))
    return run


def state_of(run: dict[str, Any], test: str) -> str:
    """The state of one test in a run; "not_discovered" when the module ran without it."""
    if test in run["tests"]:
        return run["tests"][test]
    if any(test.startswith(f"{group}.") for group in run["groups"]):
        return "skipped"
    return "not_discovered" if run["state"] in ("ran", "no_tests") else "not_run"


def compare(module: str, before: dict[str, Any], after: dict[str, Any], again: dict[str, Any]) -> dict[str, Any]:
    """The evidence of one module: BEFORE is its run on the old code, AFTER and AGAIN are two on the new code."""
    names = sorted(before["tests"].keys() | after["tests"].keys())
    unstable = [
        test
        for test in sorted(after["tests"].keys() | again["tests"].keys())
        if "unknown" not in (pair := (state_of(after, test), state_of(again, test))) and pair[0] != pair[1]
    ]
    # A command that prints no names: what ran, did not fail and was not skipped has passed.
    rest = after["unnamed"] > 0 or "unknown" in after["tests"].values()
    rest = rest and max(after["hidden"], again["hidden"]) <= before["hidden"]

    def passes(test: str) -> bool:
        state = after["tests"].get(test, "unknown")
        return test not in unstable and (state == "passed" or (state == "unknown" and rest))

    proven = [test for test in names if before["tests"].get(test) == "failed" and passes(test)]
    new = any(passes(test) for test in after["tests"] if test not in before["tests"])
    new = new or (again["state"] == "ran" and after["unnamed"] > after["hidden"])
    kind = "none"
    if proven:
        kind = "failed_before"
    elif before["state"] in ("not_loaded", "not_finished") and after["state"] == "ran" and new:
        kind = f"{before['state']}_before"
    return {
        "module": module,
        "evidence": kind,
        "old_code": before["state"],
        "new_code": after["state"],
        "proven_by": proven,
        "unstable": unstable,
        "tests": [{"test": t, "old_code": state_of(before, t), "new_code": state_of(after, t)} for t in names],
    }


def short(module: str, test: str) -> str:
    """MODULE's file name and the TEST without the name of the module in it."""
    return f"{Path(module).name}: {f'.{test}'.rpartition(f'.{Path(module).stem}.')[2].removeprefix('.')}"


def lost(module: str, old: dict[str, Any], new: dict[str, Any]) -> tuple[list[str], list[str]]:
    """(gone, skipped now) of the tests that ran in OLD, the module as it was, on the old code."""
    ran = [test for test, state in old["tests"].items() if state in ("passed", "failed", "unknown")]
    gone = [t for t in ran if state_of(new, t) == "not_discovered" and not new["unnamed"]]
    return [short(module, t) for t in gone], [short(module, t) for t in ran if state_of(new, t) == "skipped"]


def python_tests(source: str) -> dict[str, tuple[str, int]]:
    """Each test method of a module: its code without comments and layout, and how many assertions it has."""
    found = {}

    def look(node: ast.AST, path: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name.startswith("test"):
                calls = [n.func for n in ast.walk(child) if isinstance(n, ast.Call)]
                words = [getattr(f, "attr", getattr(f, "id", "")) for f in calls]
                count = sum(isinstance(n, ast.Assert) for n in ast.walk(child))
                found[path + child.name] = (
                    ast.dump(child),
                    count + sum(w.startswith("assert") or w in ("fail", "raises", "warns") for w in words),
                )
            else:
                look(child, f"{path}{child.name}." if isinstance(child, ast.ClassDef) else path)

    try:
        look(ast.parse(source), "")
    except (SyntaxError, ValueError, RecursionError):  # not Python: a run says so
        return {}
    return found


def jest_tests(source: str) -> dict[str, tuple[str, int]]:
    """The same for Jest, by the look of the text: a test ends at the line that is indented like its first one."""
    found = {}
    for match in JEST_NAME.finditer(source):
        first, *rows = source[source.rfind("\n", 0, match.start("name")) + 1 :].splitlines()
        deep = len(first) - len(first.lstrip())
        if not first.rstrip().endswith((");", ")")):
            end = next((n for n, row in enumerate(rows, 1) if row.strip() and len(row) - len(row.lstrip()) <= deep), 0)
            first = "\n".join([first, *rows[: end or len(rows)]])
        found[match["name"]] = (" ".join(first.split()), len(re.findall(r"\b(?:expect|assert)\w*(?:\.\w+)?\(", first)))
    return found


def rewritten(module: str, old: str, new: str) -> tuple[list[str], list[dict[str, Any]]]:
    """(tests that are not in the new text, tests with another body and their number of assertions, then and now)."""
    then, now = (python_tests(t) if module.endswith(".py") else jest_tests(t) for t in (old, new))
    changed = [
        {"test": f"{Path(module).name}: {name}", "assertions_before": then[name][1], "assertions_now": now[name][1]}
        for name in sorted(then.keys() & now.keys())
        if then[name][0] != now[name][0]
    ]
    return [f"{Path(module).name}: {name}" for name in sorted(then.keys() - now.keys())], changed
