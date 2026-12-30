"""Job 3: run the patch's tests and the repository's checks. This job has no secret and no write access.

    python -m factory.verify --target NAME --patch FILE --repo DIR --out FILE

The proof: a changed test module fails on the old code, and every one passes on the new code. A test that already failed
before the patch, with the old code and the old tests, does not count against it. A module whose tests were all skipped
proves nothing.

With FACTORY_JAIL=1, as in verify.yml and prove.yml, everything the target runs is shut in: it can write to a copy of
the checkout and to an empty /tmp with a home folder in it, not to .git, to this script or to its answer, and it has no
network. The copy is thrown away. What a test leaves behind, such as a link to a file outside, never reaches the
checkout this script works in, so it cannot lead this script to write outside the jail.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from factory import gate, jest, mutate
from factory.common import git, load_target, set_output, stop, write_json

TIMEOUT = 600
MAX_REPORT = 50_000_000  # bytes
TAIL = 1500  # how much of a command's output goes to the log
FAILED = re.compile(r"^(?:FAIL|ERROR): (.+)$", re.MULTILINE)


RAN = re.compile(r"^Ran (\d+) tests? in ", re.MULTILINE)
TEST_NAME = re.compile(r"^\s*(?:async\s+)?def (test\w*)", re.MULTILINE)
JEST_NAME = re.compile(r"""^\s*(?:it|test)(?:\.\w+)?\(\s*(?P<quote>['"`])(?P<name>.*?)(?P=quote)""", re.MULTILINE)


def is_jailed() -> bool:
    return os.environ.get("FACTORY_JAIL") == "1"


def checkout_of(cwd: Path) -> Path:
    here = Path(os.path.abspath(cwd))
    return next((p for p in (here, *here.parents) if (p / ".git").exists()), here)


@contextlib.contextmanager
def copied(repo: Path) -> Iterator[Path | None]:
    """A copy of REPO for commands that belong together, thrown away after them. None without the jail."""
    if not is_jailed():
        yield None
        return
    scratch = Path(tempfile.mkdtemp(prefix="factory-copy-")).resolve()
    try:
        # A copy that fails stops the job: nothing may run in the checkout itself instead.
        subprocess.run(["cp", "-a", "--reflink=auto", str(repo.resolve()), str(scratch / "checkout")], check=True)
        yield scratch / "checkout"
    finally:
        subprocess.run(["rm", "-rf", "--", str(scratch)], check=False)


def read_report(name: str, repo: Path, copy: Path | None) -> str:
    """A file a command of the target wrote at the top of its checkout. It may be a link to anywhere, or have no end."""
    file = (copy or repo) / name
    if file.is_symlink() or not file.is_file() or file.stat().st_size > MAX_REPORT:
        raise OSError(f"{name} is not a report")
    return file.read_text("utf-8")


def jailed(command: list[str], cwd: Path, copy: Path) -> list[str]:
    """COMMAND inside bubblewrap, which shows it COPY in the place of the checkout. What it starts ends with it.

    CWD is only looked up inside, where a link that leads out of the checkout leads to something read-only.
    """
    checkout = checkout_of(cwd)
    root = checkout.resolve()
    here = root / Path(os.path.abspath(cwd)).relative_to(checkout)
    shut = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--ro-bind", "/", "/", "--dev", "/dev"]
    shut += ["--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", "/run", "--bind", str(copy), str(root)]
    if (root / ".git").exists():
        shut += ["--ro-bind", str(copy / ".git"), str(root / ".git")]
    shut += ["--dir", "/tmp/home", "--setenv", "HOME", "/tmp/home"]  # tests may write to a home folder
    return [*shut, "--chdir", str(here), "--", *command]


def check_jail(repo: Path) -> None:
    """A jail that does not start would look like failing tests, and one that nobody set up would not be missed."""
    if os.environ.get("FACTORY_JAIL") not in ("0", "1"):
        stop("The checks did not run: set FACTORY_JAIL to 1, or to 0 to run the code of the change without a jail.")
    if is_jailed():
        works, said = run(["true"], repo)
        if not works:
            stop(f"The checks did not run: bubblewrap does not start here. {said[-300:]}")


def others(repo: Path, target: dict[str, Any]) -> set[str]:
    """Every file git does not follow, the ignored ones too. With a "test_build" those are left alone: a compiler that
    remembers what it wrote does not write it again when it is gone."""
    built = ["--exclude-standard"] if target.get("test_build") else []
    return set(filter(None, git("ls-files", "--others", *built, "-z", cwd=repo).split("\0")))


def put_back(repo: Path, target: dict[str, Any], known: set[str]) -> None:
    """The checkout as the change has it: also without a file it deletes, and without what a test left behind."""
    git("restore", "--worktree", "--", ".", cwd=repo)
    for name in others(repo, target) - known:
        path = repo / name
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)


def removed_tests(modules: list[str], repo: Path) -> list[str]:
    """The tests that were in these modules before the change and are not any more."""
    lost = []
    for module in modules:
        sides = [git("show", f"{side}:{module}", cwd=repo) for side in ("HEAD", "")]
        if module.endswith(".py"):
            names = [set(TEST_NAME.findall(text)) for text in sides]
        else:
            names = [{found["name"] for found in JEST_NAME.finditer(text)} for text in sides]
        lost += [f"{Path(module).name}: {name}" for name in sorted(names[0] - names[1])]
    return lost


def all_skipped(output: str) -> bool:
    """Whether a module that passed ran no test at all."""
    count = RAN.findall(output)
    skipped = re.findall(r"skipped=(\d+)", output.rstrip().rsplit("\n", 1)[-1])
    return bool(count) and int(count[-1]) <= int(skipped[0] if skipped else 0)


def run(command: list[str], cwd: Path, timeout: float = TIMEOUT, copy: Path | None = None) -> tuple[bool, str]:
    """Whether COMMAND passed, and what it printed. In the jail it runs in COPY, or in a copy of its own."""
    program = command[0]
    if is_jailed():
        if copy is None:
            with copied(checkout_of(cwd)) as own:
                return run(command, cwd, timeout, own)
        if shutil.which(program) is None:
            return False, f"{program} is not installed"
        command = jailed(command, cwd, copy)
    try:
        done = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired:
        return False, f"stopped after {timeout:.0f} seconds"
    except FileNotFoundError:
        return False, f"{command[0]} is not installed"
    return done.returncode == 0, done.stdout + done.stderr


def build(repo: Path, target: dict[str, Any], copy: Path | None = None) -> bool:
    """What must be compiled again before tests see the code as it is now. Most targets need nothing."""
    for command in target.get("test_build", []):
        passed, output = run(command, repo, copy=copy)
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
    modules: list[str],
    repo: Path,
    target: dict[str, Any],
    timeout: float = TIMEOUT,
    quiet: bool = False,
    idle: set[str] | None = None,
) -> dict[str, set[str] | None]:
    """The failed tests of each module; empty when it passes, None when it did not run to its end.

    IDLE collects the modules that passed because every test was skipped.
    """
    with copied(repo) as copy:
        return run_in(copy, modules, repo, target, timeout, quiet, idle)


def run_in(
    copy: Path | None,
    modules: list[str],
    repo: Path,
    target: dict[str, Any],
    timeout: float,
    quiet: bool,
    idle: set[str] | None,
) -> dict[str, set[str] | None]:
    results: dict[str, set[str] | None] = {}
    if not build(repo, target, copy):
        return dict.fromkeys(modules)
    for module in modules:
        if target.get("test_format") == "jest":
            found, output = jest.run(
                module,
                repo,
                target,
                lambda command, cwd: run(command, cwd, timeout, copy),
                lambda name: read_report(name, repo, copy),
            )
            results[module] = None if "error" in found or not found["ran"] else set(found["failed"])
            if not quiet:
                print(f"--- {module}: {found}\n{output[-TAIL:]}")
            continue
        command = [part.replace("{name}", Path(module).name) for part in target["test_command"]]
        passed, output = run(command, repo / target["test_cwd"], timeout, copy)
        ended = output.rstrip().rsplit("\n", 1)[-1].startswith("FAILED (")
        results[module] = set() if passed else (set(FAILED.findall(output)) or None) if ended else None
        if idle is not None and passed and all_skipped(output):
            idle.add(module)
        if not quiet:
            print(f"--- {module}: {'pass' if passed else 'fail'}\n{output[-TAIL:]}")
    return results


def run_checks(repo: Path, target: dict[str, Any]) -> Iterator[tuple[str, bool, str]]:
    """Every check of the target: the command, whether it passed, and what it printed."""
    if not target["checks"]:
        return
    with copied(repo) as copy:
        if copy is not None:
            build(repo, target, copy)  # what the tests built is gone with their copy
        for command in target["checks"]:
            yield " ".join(command), *run(command, repo, copy=copy)


def old_failures(
    modules: list[str], files: list[dict[str, Any]], repo: Path, target: dict[str, Any], known: set[str]
) -> dict[str, Any]:
    """What fails in these modules without any of the patch. The working tree is put back afterwards."""
    for file in files:
        if file["status"] == "A":
            (repo / file["path"]).unlink()
    git("restore", "--source=HEAD", "--worktree", "--", ".", cwd=repo)
    failed = run_tests(modules, repo, target)
    put_back(repo, target, known)
    return failed


def prove(
    module: str, before: set[str] | None, after: set[str] | None, old: set[str], idle: bool = False
) -> dict[str, Any]:
    known = sorted(after & old) if after else []
    passes = after is not None and after <= old
    fails = not idle and (before is None or bool(before - (after or set())))
    row = {"module": module, "fails_before": fails, "passes_after": passes, "failed_already": known}
    return row | ({"all_skipped": True} if idle else {})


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
    known = others(repo, target)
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
    put_back(repo, target, known)
    start, idle = time.monotonic(), set[str]()
    after = run_tests(tests, repo, target, idle=idle)
    seconds = time.monotonic() - start
    put_back(repo, target, known)
    suspects = [f["path"] for f in files if f["path"] in tests and f["status"] == "M" and after[f["path"]]]
    old = old_failures(suspects, files, repo, target, known) if suspects else {}
    report["proof"] = [prove(t, before[t], after[t], old.get(t) or set(), t in idle) for t in tests]
    report["removed_tests"] = removed_tests(
        [f["path"] for f in files if f["path"] in tests and f["status"] == "M"], repo
    )
    for command, passed, output in run_checks(repo, target):
        print(f"--- {command}: {'pass' if passed else 'fail'}\n{output[-TAIL:]}")
        report["checks"].append({"command": command, "passed": passed})
    proven = any(p["fails_before"] for p in report["proof"]) and all(p["passes_after"] for p in report["proof"])
    report["ok"] = proven and all(c["passed"] for c in report["checks"])
    if report["ok"]:
        put_back(repo, target, known)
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
    check_jail(args.repo)
    report = verify(args.patch, args.repo, load_target(args.target))
    write_json(args.out, report)
    set_output(ok=str(report["ok"]).lower())


if __name__ == "__main__":
    main()
