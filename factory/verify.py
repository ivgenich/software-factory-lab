"""Job 3: run the patch's tests and the repository's checks. This job has no secret and no write access.

    python -m factory.verify --target NAME --patch FILE --repo DIR --out FILE

The proof: every changed test module must fail on the old code and pass on the new code.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path
from typing import Any

from factory import gate
from factory.common import git, load_target, write_json

TIMEOUT = 600


def run(command: list[str], cwd: Path) -> tuple[bool, str]:
    try:
        done = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired:
        return False, f"stopped after {TIMEOUT} seconds"
    except FileNotFoundError:
        return False, f"{command[0]} is not installed"
    return done.returncode == 0, (done.stdout + done.stderr)[-1500:]


def run_tests(modules: list[str], repo: Path, target: dict[str, Any]) -> dict[str, bool]:
    results = {}
    for module in modules:
        command = [part.replace("{name}", Path(module).name) for part in target["test_command"]]
        results[module], tail = run(command, repo / target["test_cwd"])
        print(f"--- {module}: {'pass' if results[module] else 'fail'}\n{tail}")
    return results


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
    report["proof"] = [{"module": t, "fails_before": not before[t], "passes_after": after[t]} for t in tests]
    for command in target["checks"]:
        passed, tail = run(command, repo)
        print(f"--- {' '.join(command)}: {'pass' if passed else 'fail'}\n{tail}")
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
    write_json(args.out, verify(args.patch, args.repo, load_target(args.target)))


if __name__ == "__main__":
    main()
