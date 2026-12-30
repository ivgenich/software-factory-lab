"""Does the reviewer's test show the problem it reports? This runs what two agents wrote: no secret, no write access.

    python -m factory.prove --target NAME --patch FILE --review FILE --repo DIR --out FILE

--repo is a clean checkout of the commit before the change. Every finding with a test gets one of these states:

- "shown": with the change, the same tests of its module fail twice, and at least one other test of it passes. That
  other test is the control: without it, a test that is itself broken would look like a bug.
- "gone": every test passes with the change. For a repair that means the problem is solved.
- "unclear": anything else, with the reason.

"before" says how the module did on the old code. A test shows what the code does, not that the reviewer is right about
what it should do, so nothing here stops a change or drops a finding.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from factory import gate, verify
from factory.common import load_target, set_output, write_json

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


def run(module: Path, repo: Path, target: dict[str, Any]) -> dict[str, Any]:
    command = [part.replace("{name}", module.name) for part in target["test_command"]]
    _, output = verify.run(command, repo / target["test_cwd"], TIMEOUT)
    print(f"--- {module.name}\n{output[-verify.TAIL :]}")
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


def prove(patch: Path, review: dict[str, Any], repo: Path, target: dict[str, Any]) -> list[dict[str, Any]]:
    """One row for each finding, in the reviewer's order."""
    pattern = target["test_paths"][0]
    rows: list[dict[str, Any]] = []
    modules: dict[int, Path] = {}
    for number, finding in enumerate(review.get("findings", []), 1):
        source = finding.get("test") or ""
        row = {"finding": number, "severity": finding["severity"], "state": "unclear", "reason": "no test was given"}
        if len(source) > MAX_TEST:
            row["reason"] = "its test is too long"
        elif source.strip():
            modules[number] = repo / pattern.replace("*", f"review_finding_{number}")
            modules[number].write_text(source, "utf-8")
        rows.append(row)
    old = {number: run(module, repo, target) for number, module in modules.items()}
    gate.apply_patch(patch, repo)
    for number, module in modules.items():
        rows[number - 1]["state"], rows[number - 1]["reason"] = state(*(run(module, repo, target) for _ in range(2)))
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
    write_json(args.out, {"findings": rows})
    print(json.dumps(rows, indent=2))
    set_output(shown=str(sum(row["state"] == "shown" for row in rows)))


if __name__ == "__main__":
    main()
