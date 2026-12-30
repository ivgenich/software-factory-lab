"""Job 3: run the patch's tests and the repository's checks. This job has no secret and no write access.

    python -m factory.verify --target NAME --patch FILE --repo DIR --out FILE

The proof: at least one changed test fails on the old code and passes on the new code, and every changed module passes
on the new code. A module that could not even be loaded on the old code is accepted as weaker evidence, and the report
says so: see evidence.py. A test that already failed before the patch, with the old code and the old tests, does not
count against it. A skipped test proves nothing, nor does one whose result changes between two runs of the new code.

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

from factory import evidence, gate, jest, mutate
from factory.common import git, load_target, set_output, show, stop, write_json

TIMEOUT = 600
MAX_REPORT = 50_000_000  # bytes
TAIL = 1500  # how much of a command's output goes to the log
FAILED = evidence.FAILED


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


def rewritten(modules: list[str], repo: Path) -> tuple[list[str], list[dict[str, Any]]]:
    """The tests that are not in the text of these modules any more, and the ones whose body the change rewrites."""
    gone, changed = [], []
    for module in modules:
        sides = [git("show", f"{side}:{module}", cwd=repo) for side in ("HEAD", "")]
        for rows, more in zip((gone, changed), evidence.rewritten(module, *sides), strict=True):
            rows.extend(more)
    return gone, changed


def all_skipped(output: str) -> bool:
    """Whether a module that passed ran no test at all."""
    count = evidence.RAN.findall(output)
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
            show(output[-TAIL:], f"--- {' '.join(command)}: fail")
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
    return {module: found["failed"] for module, found in run_modules(modules, repo, target, timeout, quiet).items()}


def run_modules(
    modules: list[str], repo: Path, target: dict[str, Any], timeout: float = TIMEOUT, quiet: bool = False
) -> dict[str, dict[str, Any]]:
    """Each module's run, as evidence.py describes it, with "idle" when it passed because every test was skipped."""
    with copied(repo) as copy:
        return run_in(copy, modules, repo, target, timeout, quiet)


def named(command: list[str]) -> list[str]:
    """The command with -v when it is unittest itself, so that it names every test and not only those that fail."""
    return [*command, "-v"] if "unittest" in command else command


def run_in(
    copy: Path | None, modules: list[str], repo: Path, target: dict[str, Any], timeout: float, quiet: bool
) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    if not build(repo, target, copy):
        return {module: evidence.of_unittest(False, "") | {"state": "not_loaded"} for module in modules}
    for module in modules:
        if target.get("test_format") == "jest":
            found, output = jest.run(
                module,
                repo,
                target,
                lambda command, cwd: run(command, cwd, timeout, copy),
                lambda name: read_report(name, repo, copy),
            )
            results[module] = jest.as_run(found)
            found.pop("tests", None)
            if not quiet:
                show(output[-TAIL:], f"--- {module}: {found}")
            continue
        command = [part.replace("{name}", Path(module).name) for part in target["test_command"]]
        passed, output = run(named(command), repo / target["test_cwd"], timeout, copy)
        results[module] = evidence.of_unittest(passed, output) | {"idle": passed and all_skipped(output)}
        if not quiet:
            show(output[-TAIL:], f"--- {module}: {'pass' if passed else 'fail'}")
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


def old_runs(
    modules: list[str], files: list[dict[str, Any]], repo: Path, target: dict[str, Any], known: set[str]
) -> dict[str, dict[str, Any]]:
    """How these modules do without any of the patch. The working tree is put back afterwards."""
    for file in files:
        if file["status"] == "A":
            (repo / file["path"]).unlink()
    git("restore", "--source=HEAD", "--worktree", "--", ".", cwd=repo)
    found = run_modules(modules, repo, target)
    put_back(repo, target, known)
    return found


def prove(
    module: str, before: dict[str, Any], after: dict[str, Any], again: dict[str, Any], old: set[str]
) -> dict[str, Any]:
    row, failed = evidence.compare(module, before, after, again), after["failed"]
    row["fails_before"] = row["evidence"] == "failed_before"  # and only then: weaker evidence has its own name
    row["passes_after"] = failed is not None and failed <= old
    row["failed_already"] = sorted(failed & old) if failed else []
    return row | ({"all_skipped": True} if after.get("idle") else {})


def strength(tests: list[str], code: list[str], repo: Path, target: dict[str, Any], seconds: float) -> dict[str, Any]:
    """The proof against small breaks in the change. It decides nothing: its own failure is only noted."""
    if not any(path.endswith(".py") for path in code):
        return {"skipped": "it only knows Python"}
    code = [path for path in code if path.endswith(".py")]
    limit = max(20.0, 5 * seconds)  # a break can make a loop endless
    try:
        return mutate.strength(repo, code, lambda: run_tests(tests, repo, target, limit, quiet=True))
    except Exception as error:  # whatever goes wrong here, the change was already judged
        show(str(error), f"--- the breaks: {type(error).__name__}")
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
    before = run_modules(tests, repo, target)
    put_back(repo, target, known)
    start = time.monotonic()
    after = run_modules(tests, repo, target)
    seconds = time.monotonic() - start
    put_back(repo, target, known)
    again = run_modules(tests, repo, target, quiet=True)
    put_back(repo, target, known)
    edited = [f["path"] for f in files if f["path"] in tests and f["status"] == "M"]
    old = old_runs(edited, files, repo, target, known) if edited else {}
    report["proof"] = [
        prove(t, before[t], after[t], again[t], (old[t]["failed"] if t in old else None) or set()) for t in tests
    ]
    report["evidence"] = min((p["evidence"] for p in report["proof"]), key=evidence.KINDS.index, default="none")
    report["removed_tests"], report["changed_tests"] = rewritten(edited, repo)
    report["skipped_now"] = []
    for module in edited:
        gone, skipped = evidence.lost(module, old[module], after[module])
        report["skipped_now"] += skipped
        # Jest runs "adds" of the text as "calc adds": such a test is on the list already.
        listed = tuple(f" {name.partition(': ')[2]}" for name in report["removed_tests"])
        report["removed_tests"] += [name for name in gone if not name.endswith(listed)]
    for command, passed, output in run_checks(repo, target):
        show(output[-TAIL:], f"--- {command}: {'pass' if passed else 'fail'}")
        report["checks"].append({"command": command, "passed": passed})
    proven = report["evidence"] != "none" and all(p["passes_after"] for p in report["proof"])
    report["ok"] = proven and all(c["passed"] for c in report["checks"])
    if report["ok"]:
        put_back(repo, target, known)
        still_there = [f["path"] for f in code if f["status"] != "D"]
        report["strength"] = strength(tests, still_there, repo, target, seconds)
        show(str(report["strength"]), "--- the breaks")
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
