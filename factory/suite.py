"""The target's whole test suite on the original and on the changed code: what fails now and did not before.

The suite is every module that "test_paths" fits, each run with "test_command" as in the proof. verify.py runs it; this
only compares. It informs the reader of the pull request and never decides whether there is one.
"""

from __future__ import annotations

from typing import Any

from factory import evidence

MINUTES = 10  # for each of the two sides, unless the target's "suite_minutes" says otherwise; 0 turns it off


def not_run(reason: str) -> dict[str, Any]:
    return {"state": "not_run", "reason": reason}


def failures(module: str, run: dict[str, Any]) -> set[str]:
    """What failed in one module, by name. A module that did not load or end counts as one failure of its own."""
    found = {evidence.short(module, test).partition(": ")[2] for test, s in run["tests"].items() if s == "failed"}
    broken = {
        test if test == evidence.COMMAND else evidence.short(module, test).partition(": ")[2] + " (its set-up)"
        for test in run.get("broken", [])
    }
    found |= {
        "not_loaded": broken or {"could not be loaded or set up"},
        "not_finished": {"did not run to its end"},
    }.get(run["state"], set())
    return {f"{module}: {name}" for name in found}


def side(runs: dict[str, dict[str, Any] | None]) -> dict[str, Any]:
    """The counts of one side. A module without a run is one that the time limit stopped or kept from starting."""
    done = [run for run in runs.values() if run]
    states = [state for run in done for state in run["tests"].values()]
    return {
        "modules": len(runs),
        "finished": len(done),
        "passed": states.count("passed") + sum(max(0, run["unnamed"] - run["hidden"]) for run in done),
        "failed": sum(len(failures(module, run)) for module, run in runs.items() if run),
        "skipped": states.count("skipped") + sum(run["hidden"] for run in done),
    }


def compare(old: dict[str, dict[str, Any] | None], new: dict[str, dict[str, Any] | None]) -> dict[str, Any]:
    """Both sides, each a run for every module. Only what ran on both is compared; a new module had no failure."""
    sides = {"old_code": side(old), "new_code": side(new)}
    for name, runs in (("original", old), ("changed", new)):
        done = [run for run in runs.values() if run]
        if not done:
            return sides | {"state": "timed_out", "reason": f"no module of the {name} code ended in time"}
        if all(run["state"] == "not_finished" for run in done):
            return sides | {"state": "unreadable", "reason": f"no result of the {name} code can be read"}
    missing = sorted(m for m in old.keys() | new.keys() if not old.get(m, True) or not new.get(m, True))
    before, now = (
        {name for module, run in runs.items() if module not in missing for name in failures(module, run)}
        for runs in (old, new)
    )
    return sides | {
        "state": "partly" if missing else "compared",
        "fails_now": sorted(now - before),
        "failed_already": sorted(now & before),
        "unstable": [],
        "not_compared": missing,
    }


def settle(found: dict[str, Any], again: dict[str, dict[str, Any] | None]) -> None:
    """AGAIN are second runs of the modules in "fails_now": what does not fail in both is unstable, not broken."""
    ended = {module: failures(module, run) for module, run in again.items() if run}
    passed = [n for n in found["fails_now"] if (m := n.partition(": ")[0]) in ended and n not in ended[m]]
    found["fails_now"] = [name for name in found["fails_now"] if name not in passed]
    found["unstable"] = passed
