"""Job 3: run the patch's tests and the repository's checks. This job has no secret and no write access.

    python -m factory.verify --target NAME --patch FILE --repo DIR --out FILE

The proof: a changed test module fails on the old code, and every one passes on the new code. A test that already failed
before the patch, with the old code and the old tests, does not count against it.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from factory import gate, jest, mutate
from factory.common import git, load_target, set_output, write_json

TIMEOUT = 600
TAIL = 1500  # how much of a command's output goes to the log
FAILED = re.compile(r"^(?:FAIL|ERROR): (.+)$", re.MULTILINE)


def run(command: list[str], cwd: Path, timeout: float = TIMEOUT) -> tuple[bool, str]:
    try:
        done = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired:
        return False, f"stopped after {timeout:.0f} seconds"
    except FileNotFoundError:
        return False, f"{command[0]} is not installed"
    return done.returncode == 0, done.stdout + done.stderr


def build(repo: Path, target: dict[str, Any]) -> bool:
    """What must be compiled again before tests see the code as it is now. Most targets need nothing."""
    for command in target.get("test_build", []):
        passed, output = run(command, repo)
        if not passed:
            print(f"--- {' '.join(command)}: fail\n{output[-TAIL:]}")
            return False
    return True


def is_code(path: str, target: dict[str, Any]) -> bool:
    """A file the proof puts back to its old state: code, but no test and nothing in a folder of tests."""
    if gate.matches(path, target["test_paths"]) or "/tests/" in f"/{path}" or "/__tests__/" in f"/{path}":
        return False
    return path.endswith(tuple(target.get("code_suffixes", [".py"])))


def run_tests(
    modules: list[str], repo: Path, target: dict[str, Any], timeout: float = TIMEOUT, quiet: bool = False
) -> dict[str, set[str] | None]:
    """The failed tests of each module; empty when it passes, None when it did not run to its end."""
    results: dict[str, set[str] | None] = {}
    if not build(repo, target):
        return dict.fromkeys(modules)
    for module in modules:
        if target.get("test_format") == "jest":
            found, output = jest.run(module, repo, target, lambda command, cwd: run(command, cwd, timeout))
            results[module] = None if "error" in found or not found["ran"] else set(found["failed"])
            if not quiet:
                print(f"--- {module}: {found}\n{output[-TAIL:]}")
            continue
        command = [part.replace("{name}", Path(module).name) for part in target["test_command"]]
        passed, output = run(command, repo / target["test_cwd"], timeout)
        ended = output.rstrip().rsplit("\n", 1)[-1].startswith("FAILED (")
        results[module] = set() if passed else (set(FAILED.findall(output)) or None) if ended else None
        if not quiet:
            print(f"--- {module}: {'pass' if passed else 'fail'}\n{output[-TAIL:]}")
    return results


def old_failures(modules: list[str], files: list[dict[str, Any]], repo: Path, target: dict[str, Any]) -> dict[str, Any]:
    """What fails in these modules without any of the patch. The working tree is put back afterwards."""
    for file in files:
        if file["status"] == "A":
            (repo / file["path"]).unlink()
    git("restore", "--source=HEAD", "--worktree", "--", ".", cwd=repo)
    failed = run_tests(modules, repo, target)
    git("restore", "--worktree", "--", ".", cwd=repo)
    return failed


def prove(module: str, before: set[str] | None, after: set[str] | None, old: set[str]) -> dict[str, Any]:
    known = sorted(after & old) if after else []
    passes = after is not None and after <= old
    fails = before is None or bool(before - (after or set()))
    return {"module": module, "fails_before": fails, "passes_after": passes, "failed_already": known}


def strength(tests: list[str], code: list[str], repo: Path, target: dict[str, Any], seconds: float) -> dict[str, Any]:
    """The proof against small breaks in the change. It decides nothing: its own failure is only noted."""
    if not any(path.endswith(".py") for path in code):
        return {"skipped": "it only knows Python"}
    code = [path for path in code if path.endswith(".py")]
    limit = max(20.0, 5 * seconds)  # a break can make a loop endless
    try:
        return mutate.strength(repo, code, lambda: run_tests(tests, repo, target, limit, quiet=True))
    except Exception as error:  # whatever goes wrong here, the change was already judged
        print(f"--- the breaks: {type(error).__name__}: {error}")
        return {"error": type(error).__name__}


def verify(patch: Path, repo: Path, target: dict[str, Any]) -> dict[str, Any]:
    report: dict[str, Any] = {"gate": gate.check(patch, repo, target), "proof": [], "checks": [], "ok": False}
    if report["gate"]:
        return report
    files = gate.changed_files(repo)
    tests = [f["path"] for f in files if gate.matches(f["path"], target["test_paths"]) and f["status"] in "AM"]
    # Old code, new tests: put every changed file that is not a test or its data back as it was.
    code = [f for f in files if is_code(f["path"], target)]
    for file in code:
        if file["status"] == "A":
            (repo / file["path"]).unlink()
        else:
            git("restore", "--source=HEAD", "--worktree", "--", file["path"], cwd=repo)
    before = run_tests(tests, repo, target)
    git("restore", "--worktree", "--", ".", cwd=repo)
    start = time.monotonic()
    after = run_tests(tests, repo, target)
    seconds = time.monotonic() - start
    suspects = [f["path"] for f in files if f["path"] in tests and f["status"] == "M" and after[f["path"]]]
    old = old_failures(suspects, files, repo, target) if suspects else {}
    report["proof"] = [prove(t, before[t], after[t], old.get(t) or set()) for t in tests]
    for command in target["checks"]:
        passed, output = run(command, repo)
        print(f"--- {' '.join(command)}: {'pass' if passed else 'fail'}\n{output[-TAIL:]}")
        report["checks"].append({"command": " ".join(command), "passed": passed})
    proven = any(p["fails_before"] for p in report["proof"]) and all(p["passes_after"] for p in report["proof"])
    report["ok"] = proven and all(c["passed"] for c in report["checks"])
    if report["ok"]:
        still_there = [f["path"] for f in code if f["status"] != "D"]
        report["strength"] = strength(tests, still_there, repo, target, seconds)
        print(f"--- the breaks: {report['strength']}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--patch", required=True, type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = verify(args.patch, args.repo, load_target(args.target))
    write_json(args.out, report)
    set_output(ok=str(report["ok"]).lower())


if __name__ == "__main__":
    main()
