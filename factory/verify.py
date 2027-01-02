"""Job 3: run the patch's tests and the repository's checks. This job has no secret and no write access.

    python -m factory.verify --target NAME --patch FILE --repo DIR --out FILE

The proof: at least one changed test fails on the old code and passes on the new code, and every changed module passes
on the new code. A module that could not even be loaded on the old code is accepted as weaker evidence, and the report
says so: see evidence.py. A test that already failed before the patch, with the old code and the old tests, does not
count against it. A skipped test proves nothing, nor does one whose result changes between two runs of the new code.

With FACTORY_JAIL=1, as in verify.yml and prove.yml, everything the target runs is shut in: it can write to a copy of
the checkout and to an empty /tmp with a home folder in it, not to .git, to this script or to its answer, and it has no
network. The copy is thrown away, and most often a layer: see Copy. What a test leaves behind, such as a link to a
file outside, never reaches the checkout this script works in, so it cannot lead this script to write outside the jail.

After a change passed, the target's whole suite runs on the old and the new code: see suite.py. It changes no verdict.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, NamedTuple

from factory import evidence, gate, jest, mutate, suite
from factory.common import git, load_target, set_output, sha256, show, stop, target_env, write_json

TIMEOUT = 600
MAX_REPORT = 50_000_000  # bytes
MAX_OUTPUT = 50_000_000  # bytes on each of stdout and stderr
SUITE_END = 45 * 60  # seconds after this script started: verify.yml stops the job after 60 minutes
SUITE_AGAIN = 120  # seconds for the second run of what fails in the suite
TEXTS = (".md", ".rst", ".txt")  # hold no fix
TAIL = 1500  # how much of a command's output goes to the log
FAILED = evidence.FAILED
# All that run() says of such a command.
NOT_RUN = re.compile(r"stopped after \d+ seconds|stopped after it printed \d+ bytes|\S+ is not installed")


def is_jailed() -> bool:
    return os.environ.get("FACTORY_JAIL") == "1"


def checkout_of(cwd: Path) -> Path:
    here = Path(os.path.abspath(cwd))
    return next((p for p in (here, *here.parents) if (p / ".git").exists()), here)


class Copy(NamedTuple):
    """What commands get in the place of the checkout.

    A layer looks like a full copy to them, without the time that one takes: the kernel (overlayfs) reads from the
    checkout, which it never changes, and puts everything they write or delete into FILES.
    """

    files: Path  # the copy itself, or of a layer only what the commands changed
    layer: bool = False


# The shell that puts a layer in its place before bubblewrap starts, in a mount namespace that ends with the command.
# It runs as the root of a user namespace, which is nobody outside. The jail below it loses that again.
LAYER = 'mount -t overlay overlay -o "$1" "$2" && shift 2 && exec "$@"'


def layered(command: list[str], repo: Path, files: Path) -> list[str]:
    """COMMAND, started where the folder "checkout" beside FILES shows REPO with the layer on top."""
    options = f"lowerdir={repo},upperdir={files},workdir={files.parent / 'work'},userxattr,index=off"
    place = str(files.parent / "checkout")
    return ["unshare", "--user", "--map-root-user", "--mount", "sh", "-c", LAYER, "sh", options, place, *command]


def layer(repo: Path, scratch: Path) -> Copy | None:
    """A layer on REPO, or None where one cannot be mounted. Tried here, so that a failure is not taken for a test's."""
    if re.search(r"[,:\\]", f"{repo}{scratch}"):  # they mean something in the options of a mount
        return None
    for name in ("layer", "work", "checkout"):
        (scratch / name).mkdir()
    works = False
    with contextlib.suppress(OSError):
        works = not subprocess.run(layered(["true"], repo, scratch / "layer"), capture_output=True).returncode
    if works:
        return Copy(scratch / "layer", layer=True)
    (scratch / "checkout").rmdir()
    return None


@contextlib.contextmanager
def copied(repo: Path, at_once: bool = False) -> Iterator[Copy | None]:
    """A copy of REPO for commands that belong together, thrown away after them. None without the jail.

    REPO may not change in the meantime. Commands that run AT_ONCE need a full copy: a layer is for one at a time.
    """
    if not is_jailed():
        yield None
        return
    scratch = Path(tempfile.mkdtemp(prefix="factory-copy-")).resolve()
    try:
        if not at_once and (found := layer(repo.resolve(), scratch)):
            yield found
            return
        # A copy that fails stops the job: nothing may run in the checkout itself instead.
        subprocess.run(["cp", "-a", "--reflink=auto", str(repo.resolve()), str(scratch / "checkout")], check=True)
        yield Copy(scratch / "checkout")
    finally:
        # The kernel leaves a folder there that nobody may open, and rm alone does not get into it.
        subprocess.run(["chmod", "-Rf", "u+rwx", "--", str(scratch / "work")], check=False)
        subprocess.run(["rm", "-rf", "--", str(scratch)], check=False)


def read_report(name: str, repo: Path, copy: Copy | None) -> str:
    """A file a command of the target wrote at the top of its checkout. It may be a link to anywhere, or have no end."""
    file = (copy.files if copy else repo) / name
    if file.is_symlink() or not file.is_file() or file.stat().st_size > MAX_REPORT:
        raise OSError(f"{name} is not a report")
    return file.read_text("utf-8")


def jailed(command: list[str], cwd: Path, copy: Copy) -> list[str]:
    """COMMAND inside bubblewrap, which shows it COPY in the place of the checkout. What it starts ends with it.

    CWD is only looked up inside, where a link that leads out of the checkout leads to something read-only.
    """
    checkout = checkout_of(cwd)
    root = checkout.resolve()
    here = root / Path(os.path.abspath(cwd)).relative_to(checkout)
    place = copy.files.parent / "checkout" if copy.layer else copy.files
    shut = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL"]
    if copy.layer:  # it starts as that root, and the command has to be the user it is without a layer
        shut += ["--unshare-user", "--uid", str(os.getuid()), "--gid", str(os.getgid())]
    shut += ["--ro-bind", "/", "/", "--dev", "/dev"]
    shut += ["--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", "/run", "--bind", str(place), str(root)]
    if (root / ".git").exists():
        shut += ["--ro-bind", str(place / ".git"), str(root / ".git")]
    shut += ["--dir", "/tmp/home", "--setenv", "HOME", "/tmp/home"]  # tests may write to a home folder
    shut += ["--chdir", str(here), "--", *command]
    return layered(shut, root, copy.files) if copy.layer else shut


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


def captured(command: list[str], cwd: Path, timeout: float) -> tuple[bool, str]:
    """Run COMMAND. One that prints without end is stopped, or it would take this script and its verdict with it."""
    with subprocess.Popen(
        command,
        cwd=cwd,
        env=target_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    ) as process:

        def end() -> None:
            """Also what it left running, which would hold its output open."""
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)

        def read(stream: Any) -> bytes:
            text = stream.read(MAX_OUTPUT + 1)
            if len(text) > MAX_OUTPUT:
                end()
            return text

        with ThreadPoolExecutor(2) as pool:
            parts = [pool.submit(read, stream) for stream in (process.stdout, process.stderr)]
            try:
                process.wait(timeout)
            except subprocess.TimeoutExpired:
                end()
                raise
            end()
            said = [part.result() for part in parts]
    if any(len(text) > MAX_OUTPUT for text in said):
        return False, f"stopped after it printed {MAX_OUTPUT} bytes"
    return process.returncode == 0, "".join(
        text.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n") for text in said
    )


def run(command: list[str], cwd: Path, timeout: float = TIMEOUT, copy: Copy | None = None) -> tuple[bool, str]:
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
        return captured(command, cwd, timeout)
    except subprocess.TimeoutExpired:  # this and the next one are read by NOT_RUN
        return False, f"stopped after {timeout:.0f} seconds"
    except FileNotFoundError:
        return False, f"{command[0]} is not installed"


def build(repo: Path, target: dict[str, Any], copy: Copy | None = None, timeout: float = TIMEOUT) -> bool:
    """What must be compiled again before tests see the code as it is now. Most targets need nothing."""
    for command in target.get("test_build", []):
        passed, output = run(command, repo, timeout, copy)
        if not passed:
            show(output[-TAIL:], f"--- {' '.join(command)}: fail")
            return False
    return True


def is_test(path: str, target: dict[str, Any]) -> bool:
    """A test, or anything in a folder of tests."""
    return gate.matches(path, target["test_paths"]) or "/tests/" in f"/{path}" or "/__tests__/" in f"/{path}"


def is_code(path: str, target: dict[str, Any]) -> bool:
    """A file the proof puts back to its old state: code, but no test and nothing in a folder of tests."""
    return not is_test(path, target) and path.endswith(tuple(target.get("code_suffixes", [".py"])))


def stayed_new(files: list[dict[str, Any]], target: dict[str, Any]) -> list[str]:
    """Changed files that the "old code" had in their new state: a fix in one of them is a fix no test can show."""
    paths = [file["path"] for file in files if not file["path"].lower().endswith(TEXTS)]
    return [path for path in paths if not is_test(path, target) and not is_code(path, target)]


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
    copy: Copy | None, modules: list[str], repo: Path, target: dict[str, Any], timeout: float, quiet: bool
) -> dict[str, dict[str, Any]]:
    if not build(repo, target, copy):
        return {module: evidence.of_unittest(False, "") | {"state": "not_loaded"} for module in modules}
    return {module: run_module(copy, module, repo, target, timeout, quiet) for module in modules}


def run_module(
    copy: Copy | None, module: str, repo: Path, target: dict[str, Any], timeout: float, quiet: bool
) -> dict[str, Any]:
    if jest.used(target):
        found, output = jest.run(
            module,
            repo,
            target,
            lambda command, cwd: run(command, cwd, timeout, copy),
            lambda name: read_report(name, repo, copy),
        )
        result = jest.as_run(found)
        found = {key: value for key, value in found.items() if key not in ("tests", "groups")}
        if not quiet:
            show(output[-TAIL:], f"--- {module}: {found}")
        return result
    command = [part.replace("{name}", Path(module).name) for part in target["test_command"]]
    passed, output = run(named(command), repo / target["test_cwd"], timeout, copy)
    if not quiet:
        show(output[-TAIL:], f"--- {module}: {'pass' if passed else 'fail'}")
    return evidence.of_unittest(passed, output) | {"idle": passed and all_skipped(output)}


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
    if report["evidence"] == "none" and (kept := stayed_new(files, target)):
        report["stayed_new"] = kept
    report["removed_tests"], report["changed_tests"] = rewritten(edited, repo)
    report["skipped_now"] = []
    for module in edited:
        gone, skipped = evidence.lost(module, old[module], after[module])
        report["skipped_now"] += skipped
        # Jest runs "adds" of the text as "calc adds", pytest test_adds as test_adds[1]: they are on the list already.
        listed = tuple(f" {name.partition(': ')[2]}" for name in report["removed_tests"])
        report["removed_tests"] += [
            n for n in gone if not n.endswith(listed) and not n.partition("[")[0].endswith(listed)
        ]
    for command, passed, output in run_checks(repo, target):
        show(output[-TAIL:], f"--- {command}: {'pass' if passed else 'fail'}")
        ended = {"ended": False} if not passed and NOT_RUN.fullmatch(output) else {}
        report["checks"].append({"command": command, "passed": passed} | ended)
    proven = report["evidence"] != "none" and all(p["passes_after"] for p in report["proof"])
    report["ok"] = proven and all(c["passed"] for c in report["checks"])
    if report["ok"]:
        put_back(repo, target, known)
        still_there = [f["path"] for f in code if f["status"] != "D"]
        report["strength"] = strength(tests, still_there, repo, target, seconds)
        show(str(report["strength"]), "--- the breaks")
    return report


def run_suite(modules: list[str], repo: Path, target: dict[str, Any], seconds: float, jobs: int = 0) -> dict[str, Any]:
    """A run of each module, some at the same time and all in one copy; None for one that did not end in SECONDS."""
    end = time.monotonic() + seconds

    def one(module: str) -> dict[str, Any] | None:
        if (left := end - time.monotonic()) <= 0:
            return None
        found = run_module(copy, module, repo, target, min(TIMEOUT, left), True)
        return None if found["state"] == "not_finished" and time.monotonic() >= end else found

    with copied(repo, at_once=True) as copy, ThreadPoolExecutor(jobs or os.cpu_count() or 2) as pool:
        if not build(repo, target, copy, seconds):
            raise RuntimeError("the code could not be built")
        return dict(zip(modules, pool.map(one, modules), strict=True))


def suite_modules(repo: Path, target: dict[str, Any], *listing: str) -> list[str]:
    """The test modules in what git lists. The command for unittest gets only a file's name, so each name runs once."""
    found = [name for name in git(*listing, "-z", cwd=repo).split("\0") if gate.matches(name, target["test_paths"])]
    return found if jest.used(target) else list({Path(name).name: name for name in found}.values())


def both_suites(repo: Path, target: dict[str, Any], seconds: float) -> dict[str, Any]:
    """The whole suite without and with the change that is in the index, SECONDS for each. A failure is only noted."""
    start = time.monotonic()
    try:
        known = others(repo, target)
        for file in gate.changed_files(repo):
            if file["status"] == "A":
                (repo / file["path"]).unlink()
        git("restore", "--source=HEAD", "--worktree", "--", ".", cwd=repo)
        old = run_suite(suite_modules(repo, target, "ls-tree", "-r", "--name-only", "HEAD"), repo, target, seconds)
        put_back(repo, target, known)
        new = run_suite(suite_modules(repo, target, "ls-files"), repo, target, seconds)
        found = suite.compare(old, new)
        if found.get("fails_now"):
            put_back(repo, target, known)
            again = sorted({name.partition(": ")[0] for name in found["fails_now"]})
            suite.settle(found, run_suite(again, repo, target, min(seconds, SUITE_AGAIN), jobs=1))
        put_back(repo, target, known)
    except Exception as error:  # whatever goes wrong here, the change was already judged
        show(str(error), f"--- the whole suite: {type(error).__name__}")
        return suite.not_run(f"it stopped with {type(error).__name__}")
    return found | {"seconds": round(time.monotonic() - start), "limit": round(seconds)}


def whole_suite(repo: Path, target: dict[str, Any], ok: bool, left: float) -> dict[str, Any]:
    """The suite when there is a reason and the time for it. LEFT is what remains for it in this job, in seconds."""
    wanted = target.get("suite_minutes", suite.MINUTES) * 60
    if not wanted:
        return suite.not_run("the target's settings turn it off")
    if not ok:
        return suite.not_run("the change did not pass its own checks")
    seconds = min(wanted, (left - SUITE_AGAIN) / 2)
    if seconds < 60:
        return suite.not_run("the proof and the checks left no time for it")
    return both_suites(repo, target, seconds)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--patch", required=True, type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    start, target = time.monotonic(), load_target(args.target)
    check_jail(args.repo)
    report = {"patch_sha256": sha256(args.patch)} | verify(args.patch, args.repo, target)
    write_json(args.out, report | {"suite": suite.not_run("it was stopped before its end")})
    set_output(ok=str(report["ok"]).lower())
    # The verdict is written. What follows can only add to the file.
    left = SUITE_END - (time.monotonic() - start)
    write_json(args.out, report | {"suite": whole_suite(args.repo, target, report["ok"], left)})


if __name__ == "__main__":
    main()
