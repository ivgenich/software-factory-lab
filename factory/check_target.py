"""Before any money is spent: do a target's settings work? No agent runs, and nothing is written to the target.

    python -m factory.check_target base --target NAME [--sha SHA]
    python -m factory.check_target run --target NAME --repo DIR

"base" finds the branch a run would start from; a run that has begun gives its commit as --sha. "run" gets a clean
checkout of it, with the target's setup done, and runs one of its test modules and all of its checks the way the verify
job does. What fails here would fail on every change, so line.yml starts no agent before this passed.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

from factory import jest, verify
from factory.common import NODE, ROOT, GitHub, git, load_target, set_output, stop
from factory.gate import ALWAYS_FORBIDDEN, matches
from factory.intake import pick_base
from factory.setup_target import lost_file

READY = (
    "The target is ready for a dry run, which ends at the preview. Whether a run may open a pull request by itself was "
    "not checked: that needs the GitHub App and the environment `publish`, and a target that runs the line in its own "
    "Actions always ends at the preview."
)


def say(kind: str, text: str) -> None:
    """A notice or a warning on the run's page, or a line on the screen."""
    print(f"::{kind}::{text.replace('%', '%25')}" if os.environ.get("GITHUB_ACTIONS") else text)


def unprotected(repo: Path, target: dict[str, Any]) -> list[str]:
    """Files of the target that the template protects and its settings do not: they can change what the checks mean."""
    template = json.loads((ROOT / "docs/target-template.json").read_text("utf-8"))["forbidden_paths"]
    decided = [*ALWAYS_FORBIDDEN, *target["forbidden_paths"], *target["allowed_exceptions"]]
    names = git("ls-files", cwd=repo).splitlines()
    return [name for name in names if matches(name, template) and not matches(name, decided)]


def cannot_start(repo: Path, target: dict[str, Any]) -> list[str]:
    """The commands that are not there after the setup, and those that miss a file they need."""
    found = []
    rows = [("test_command", target["test_command"])]
    rows += [(key, command) for key in ("test_build", "checks") for command in target.get(key, [])]
    for key, command in rows:
        if shutil.which(command[0]) is None:
            found.append(f"`{key}`: {command[0]} is not installed after `setup`")
        elif key != "test_command" and (lost := lost_file(command, repo)):
            found.append(f"`{key}`: {' '.join(command)} needs {lost}, which is not there")
    return list(dict.fromkeys(found))


def spread(modules: list[str]) -> list[str]:
    """One module of each folder before the second of any: the tests in one folder may all need the same thing."""
    seen: Counter[str] = Counter()
    turns = {}
    for module in modules:
        folder = str(Path(module).parent)
        turns[module] = seen[folder]
        seen[folder] += 1
    return sorted(modules, key=turns.__getitem__)


def test_problem(modules: list[str], repo: Path, target: dict[str, Any]) -> str:
    """Why the tests cannot be used, or an empty string. The first module that passes will do: one may need something
    that is not there."""
    for module in spread(modules)[:5]:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            passed = verify.run_tests([module], repo, target)[module] == set()
        print(printed.getvalue())
        if passed:
            if jest.used(target) or re.search(r"^(?:\| )?Ran \d+ tests? in ", printed.getvalue(), re.M):
                return ""
            return (
                "`test_command` passes, but does not print what unittest prints: another runner needs a `test_format`"
            )
    return "`test_command`: none of the first test modules passes (they run without network)"


def failures(repo: Path, target: dict[str, Any]) -> list[str]:
    """What does not work on the target's own code."""
    found = []
    if not (repo / target["rules_file"]).is_file():
        found.append(f"`rules_file`: there is no {target['rules_file']}")
    if target.get("test_format") not in NODE and not (repo / target["test_cwd"]).is_dir():
        return [*found, f"`test_cwd`: there is no folder {target['test_cwd']}"]
    modules = [name for name in git("ls-files", cwd=repo).splitlines() if matches(name, target["test_paths"])]
    if not modules:
        found.append("`test_paths` fits no file")
    elif target.get("test_format") in NODE and not (jest.package(modules[0], repo) / "package.json").is_file():
        found.append(f"`test_format`: there is no package.json above {modules[0]}")
    found += cannot_start(repo, target)
    if found:
        return found
    if problem := test_problem(modules, repo, target):
        found.append(problem)
    for command, passed, output in verify.run_checks(repo, target):
        verify.show(output[-verify.TAIL :], f"--- {command}: {'pass' if passed else 'fail'}")
        if not passed:
            found.append(f"`checks`: {command} fails on the target's own code")
    return found


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["base", "run"])
    parser.add_argument("--target", required=True)
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--sha", default="")
    args = parser.parse_args()
    target = load_target(args.target)
    if args.step == "base" and args.sha:
        set_output(repo=target["repo"], python=target["python"], base=args.sha)
        return
    if args.step == "base":
        api = GitHub(target["repo"], os.environ["GITHUB_TOKEN"])
        names = [row["name"] for row in api.pages("branches")]
        base = pick_base(names, [row["name"] for row in api.pages("tags")], target["base_branch_pattern"])
        if base is None:
            stop("No branch fits `base_branch_pattern`, or the version of each one that does has a tag already.")
        print(f"A run would start from {base}.")
        set_output(repo=target["repo"], python=target["python"], base=base)
        return
    verify.check_jail(args.repo)
    if loose := unprotected(args.repo, target):
        more = f" and {len(loose) - 10} more" if len(loose) > 10 else ""
        why = "A change may touch files that can decide how tests and checks run"
        say("warning", f"{why}: {', '.join(loose[:10])}{more}. Add them to `forbidden_paths`.")
    if found := failures(args.repo, target):
        stop(
            f"The target is not ready, not even for a dry run: {'; '.join(found)}. Every change would fail the "
            "same way, so repair this on the base branch or in the settings first. A test or check that fails only now "
            "and then has to be repaired, too."
        )
    say("notice", READY)


if __name__ == "__main__":
    main()
