"""Do the cases of the old experiments have to run for this change? checks.yml asks, and they take about 20 minutes.

    git diff --name-only --no-renames HEAD^1 HEAD | python -m factory.relevant

They run unless every changed file is known not to matter to them. Code matters when the commands in the workflow
import it, directly or not.
"""

from __future__ import annotations

import ast
import re
import sys

from factory.common import ROOT, set_output

STARTS = ("experiment", "review_experiment", "setup_target")  # what the two jobs in checks.yml run
EXPERIMENTS = ("001", "002", "006")
TARGET = "coach-mcp-for-garmin"
NEVER = re.compile(r"(?:docs|tests|agent)/.+|[^/]+\.md|experiments/\d+/README\.md|LICENSE|ruff\.toml|\.gitignore")


def imported(name: str) -> set[str]:
    """The names a module takes from this package, wherever in it the import stands."""
    file, found = ROOT / "factory" / f"{name}.py", set()
    for node in ast.walk(ast.parse(file.read_text("utf-8"))) if file.is_file() else ():
        if isinstance(node, ast.ImportFrom) and node.module == "factory":
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith("factory."):
            found.add(node.module.split(".")[1])
        elif isinstance(node, ast.Import):
            found |= {alias.name.split(".")[1] for alias in node.names if alias.name.startswith("factory.")}
    return found


def modules() -> set[str]:
    """Every module the cases run."""
    found, left = {"__init__"}, set(STARTS)
    while left:
        name = left.pop()
        found.add(name)
        left |= imported(name) - found
    return found


def matters(path: str, used: set[str]) -> bool:
    if NEVER.fullmatch(path):
        return False
    if code := re.fullmatch(r"factory/(\w+)\.py", path):
        return code[1] in used
    if flow := re.fullmatch(r"\.github/workflows/([^/]+)", path):
        return flow[1] == "checks.yml"
    if case := re.match(r"experiments/(\d+)/", path):
        return case[1] in EXPERIMENTS
    if target := re.fullmatch(r"targets/([^/]+)\.(?:json|md)", path):
        return target[1] == TARGET
    return True  # not known, so the cases run


def main() -> None:
    paths, used = sys.stdin.read().splitlines(), modules()
    because = [path for path in paths if matters(path, used)]
    # No path at all is a list that went wrong, not a change without files.
    run = bool(because) or not paths
    print(
        "The cases run for: " + (", ".join(because) or "no list of changed files") if run else "The cases do not run."
    )
    set_output(cases="yes" if run else "no")


if __name__ == "__main__":
    main()
