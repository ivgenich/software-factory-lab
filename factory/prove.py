"""Does the reviewer's test show the problem it reports? This runs what two agents wrote: no secret, no write access.

    python -m factory.prove --target NAME --patch FILE --review FILE --repo DIR --out FILE

--repo is a clean checkout of the commit before the change. Every finding with a test gets one of these states:

- "shown": with the change, the same tests of its module fail twice, and at least one other test of it passes. That
  other test is the control: without it, a test that is itself broken would look like a bug.
- "gone": every test passes with the change. For a repair that means the problem is solved.
- "unclear": anything else, with the reason.

"before" says how the module did on the old code. A test shows what the code does, not that the reviewer is right about
what it should do, so nothing here drops a finding. A note that is "shown" goes to the repair as well: see
promoted() in factory/review.py.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from factory import gate, jest, verify
from factory.common import git, load_target, set_output, sha256, show, write_json

TIMEOUT = 180
MAX_TEST = 20_000
NOT_A_TEST = ("_FailedTest", "setUpClass", "setUpModule", "tearDownClass", "tearDownModule")


def outcome(output: str) -> dict[str, Any]:
    """What one run of a module says: {ran, failed, passed}, or {error} when it did not run as a test module."""
    count = re.findall(r"^Ran (\d+) tests? in ", output, re.MULTILINE)
    if not count:
        return {"error": "it did not run to its end"}
    failed = {name.split(")")[0] for name in verify.FAILED.findall(output)}  # subtests count as their test
    if any(word in name for name in failed for word in NOT_A_TEST):
        return {"error": "it could not be loaded"}
    skipped = re.findall(r"skipped=(\d+)", output.rstrip().rsplit("\n", 1)[-1])
    ran = int(count[-1])
    return {"ran": ran, "failed": sorted(failed), "passed": ran - len(failed) - int(skipped[0] if skipped else 0)}


def run(module: Path, repo: Path, target: dict[str, Any], copy: verify.Copy | None = None) -> dict[str, Any]:
    if copy is None and verify.is_jailed():
        with verify.copied(repo) as own:
            return run(module, repo, target, own)
    if jest.used(target):
        found, output = jest.run(
            module.relative_to(repo).as_posix(),
            repo,
            target,
            lambda command, cwd: verify.run(command, cwd, TIMEOUT, copy),
            lambda name: verify.read_report(name, repo, copy),
        )
        show(output[-verify.TAIL :], f"--- {module.name}")
        return {"error": jest.NOT_LOADED} if found.get("broken") else found
    command = [part.replace("{name}", module.name) for part in target["test_command"]]
    _, output = verify.run(command, repo / target["test_cwd"], TIMEOUT, copy)
    show(output[-verify.TAIL :], f"--- {module.name}")
    return outcome(output)


def state(first: dict[str, Any], second: dict[str, Any]) -> tuple[str, str]:
    if "error" in first:
        return "unclear", first["error"]
    if first != second:
        return "unclear", "its two runs differ"
    if first["failed"]:
        return ("shown", "") if first["passed"] > 0 else ("unclear", "no test of it passes, so it may be broken itself")
    return ("gone", "") if first["passed"] > 0 else ("unclear", "it ran no test")


def before(old: dict[str, Any]) -> str:
    return "not runnable" if "error" in old or not old["ran"] else "failed" if old["failed"] else "passed"


def place(patch: Path, repo: Path, target: dict[str, Any], number: int) -> Path | None:
    """Where the test of a finding goes: beside the first test module the change touches, or in the one test folder."""
    name = target.get("review_test_name")
    if not name:
        return repo / target["test_paths"][0].replace("*", f"review_finding_{number}")
    rows = git("apply", "--numstat", "-z", str(patch.resolve()), cwd=repo).split("\0")
    tests = [row.split("\t", 2)[2] for row in rows if row and gate.matches(row.split("\t", 2)[2], target["test_paths"])]
    return repo / Path(tests[0]).parent / name.replace("{number}", str(number)) if tests else None


def prove(patch: Path, review: dict[str, Any], repo: Path, target: dict[str, Any]) -> list[dict[str, Any]]:
    """One row for each finding, in the reviewer's order."""
    rows: list[dict[str, Any]] = []
    modules: dict[int, Path] = {}
    for number, finding in enumerate(review.get("findings", []), 1):
        source = finding.get("test") or ""
        row = {"finding": number, "severity": finding["severity"], "state": "unclear", "reason": "no test was given"}
        if len(source) > MAX_TEST:
            row["reason"] = "its test is too long"
        elif source.strip():
            module = place(patch, repo, target, number)
            if module is None:
                row["reason"] = "the change has no test module to put it beside"
            else:
                module.parent.mkdir(parents=True, exist_ok=True)
                module.write_text(source, "utf-8")
                modules[number] = module
        rows.append(row)
    with verify.copied(repo) as copy:
        verify.build(repo, target, copy)
        old = {number: run(module, repo, target, copy) for number, module in modules.items()}
    gate.apply_patch(patch, repo)
    with verify.copied(repo) as copy:
        verify.build(repo, target, copy)
        for number, module in modules.items():
            twice = [run(module, repo, target, copy) for _ in range(2)]
            rows[number - 1]["state"], rows[number - 1]["reason"] = state(*twice)
            rows[number - 1]["before"] = before(old[number])
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    for name in ("--patch", "--review", "--repo", "--out"):
        parser.add_argument(name, required=True, type=Path)
    args = parser.parse_args()
    review = json.loads(args.review.read_text("utf-8"))
    verify.check_jail(args.repo)
    rows = prove(args.patch, review, args.repo, load_target(args.target))
    write_json(args.out, {"patch_sha256": sha256(args.patch), "findings": rows})
    print(json.dumps(rows, indent=2))
    shown = [row for row in rows if row["state"] == "shown"]
    set_output(shown=str(len(shown)), notes=str(sum(row["severity"] == "note" for row in shown)))


if __name__ == "__main__":
    main()
