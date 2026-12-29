"""Job 3: run the patch's tests and the repository's checks. This job has no secret and no write access.

    python -m factory.verify --target NAME --patch FILE --repo DIR --out FILE

The proof: a changed test module fails on the old code, and every one passes on the new code. A test that already failed
before the patch, with the old code and the old tests, does not count against it.
"""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path
from typing import Any

from factory import gate
from factory.common import git, load_target, set_output, write_json

TIMEOUT = 600
TAIL = 1500  # how much of a command's output goes to the log
FAILED = re.compile(r"^(?:FAIL|ERROR): (.+)$", re.MULTILINE)


def run(command: list[str], cwd: Path) -> tuple[bool, str]:
    try:
        done = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired:
        return False, f"stopped after {TIMEOUT} seconds"
    except FileNotFoundError:
        return False, f"{command[0]} is not installed"
    return done.returncode == 0, done.stdout + done.stderr


def run_tests(modules: list[str], repo: Path, target: dict[str, Any]) -> dict[str, set[str] | None]:
    """The failed tests of each module; empty when it passes, None when it did not run to its end."""
    results: dict[str, set[str] | None] = {}
    for module in modules:
        command = [part.replace("{name}", Path(module).name) for part in target["test_command"]]
        passed, output = run(command, repo / target["test_cwd"])
        ended = output.rstrip().rsplit("\n", 1)[-1].startswith("FAILED (")
        results[module] = set() if passed else (set(FAILED.findall(output)) or None) if ended else None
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


def verify(patch: Path, repo: Path, target: dict[str, Any]) -> dict[str, Any]:
    report: dict[str, Any] = {"gate": gate.check(patch, repo, target), "proof": [], "checks": [], "ok": False}
    if report["gate"]:
        return report
    files = gate.changed_files(repo)
    tests = [f["path"] for f in files if gate.matches(f["path"], target["test_paths"]) and f["status"] in "AM"]
    # Old code, new tests: put every changed file under ext/ that is not a test or its data back as it was.
    code = [f for f in files if f["path"].endswith(".py") and "/tests/" not in f["path"]]
    for file in code:
        if file["status"] == "A":
            (repo / file["path"]).unlink()
        else:
            git("restore", "--source=HEAD", "--worktree", "--", file["path"], cwd=repo)
    before = run_tests(tests, repo, target)
    git("restore", "--worktree", "--", ".", cwd=repo)
    after = run_tests(tests, repo, target)
    suspects = [f["path"] for f in files if f["path"] in tests and f["status"] == "M" and after[f["path"]]]
    old = old_failures(suspects, files, repo, target) if suspects else {}
    report["proof"] = [prove(t, before[t], after[t], old.get(t) or set()) for t in tests]
    for command in target["checks"]:
        passed, output = run(command, repo)
        print(f"--- {' '.join(command)}: {'pass' if passed else 'fail'}\n{output[-TAIL:]}")
        report["checks"].append({"command": " ".join(command), "passed": passed})
    proven = any(p["fails_before"] for p in report["proof"]) and all(p["passes_after"] for p in report["proof"])
    report["ok"] = proven and all(c["passed"] for c in report["checks"])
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
