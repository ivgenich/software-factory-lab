"""Before any money is spent: do a target's settings work? No agent runs, and nothing is written to the target.

    python -m factory.check_target base --target NAME
    python -m factory.check_target run --target NAME --repo DIR

"base" finds the branch a run would start from. "run" gets a clean checkout of it, with the target's setup done, and
runs one of its test modules and all of its checks the way the verify job does. What fails here
would fail on every change.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from factory import verify
from factory.common import GitHub, git, load_target, set_output, stop
from factory.gate import matches
from factory.intake import pick_base


def failures(repo: Path, target: dict[str, Any]) -> list[str]:
    """What does not work on the target's own code."""
    found = []
    if not (repo / target["rules_file"]).is_file():
        found.append(f"`rules_file`: there is no {target['rules_file']}")
    if target.get("test_format") != "jest" and not (repo / target["test_cwd"]).is_dir():
        return [*found, f"`test_cwd`: there is no folder {target['test_cwd']}"]
    modules = [name for name in git("ls-files", cwd=repo).splitlines() if matches(name, target["test_paths"])]
    if not modules:
        found.append("`test_paths` fits no file")
    # The first that passes will do: one module may need something that is not there.
    elif not any(got == set() for got in (verify.run_tests([m], repo, target)[m] for m in modules[:5])):
        found.append("`test_command`: none of the first test modules passes")
    for command in target["checks"]:
        passed, output = verify.run(command, repo)
        print(f"--- {' '.join(command)}: {'pass' if passed else 'fail'}\n{output[-verify.TAIL :]}")
        if not passed:
            found.append(f"`checks`: {' '.join(command)} fails on the target's own code")
    return found


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["base", "run"])
    parser.add_argument("--target", required=True)
    parser.add_argument("--repo", type=Path)
    args = parser.parse_args()
    target = load_target(args.target)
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
    if found := failures(args.repo, target):
        stop(f"The target is not ready: {'; '.join(found)}.")
    print("The target is ready for a dry run.")


if __name__ == "__main__":
    main()
