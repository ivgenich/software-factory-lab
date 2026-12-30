"""Where do the change's own tests notice nothing? The reviewer gets this list, so that it looks there first.

    python -m factory.gaps --target NAME --repo DIR --task FILE

--repo holds the change, staged, and --task the reviewer's task: the list goes into it. It is what mutate.py finds, in
less time than verify.py gives it, because the reviewer waits for it. Without a list the review goes on as before. The
tests run shut in, as in verify.py: this machine gets a key later.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path
from typing import Any

from factory import gate, mutate, verify
from factory.common import git, load_target, show, stop
from factory.report import code

SECONDS = 120  # for all breaks; the first run of the tests comes on top
SLOWEST = 30.0  # seconds for one run of all these tests: with slower ones too few breaks fit in


def find(repo: Path, target: dict[str, Any], seconds: float = SECONDS) -> list[dict[str, Any]]:
    """The breaks that no test of the change noticed. Empty also when that cannot be measured here."""
    files = gate.changed_files(repo)
    tests = [f["path"] for f in files if gate.matches(f["path"], target["test_paths"]) and f["status"] in "AM"]
    changed = [f["path"] for f in files if verify.is_code(f["path"], target) and f["status"] != "D"]
    changed = [path for path in changed if path.endswith(".py")]
    if not tests or not changed:
        return []
    start = time.monotonic()
    for test in tests:
        left = SLOWEST - (time.monotonic() - start)
        if left <= 0 or verify.run_modules([test], repo, target, left, quiet=True)[test]["state"] != "ran":
            return []  # too slow, or it does not run: `verify` says so. One that fails can still notice a break
    limit = min(SLOWEST, max(10.0, 5 * (time.monotonic() - start)))  # a break can make a loop endless
    got = mutate.strength(
        repo, changed, lambda: verify.run_tests(tests, repo, target, limit, quiet=True), seconds=seconds
    )
    return got["unnoticed"]


def told(task: str, rows: list[dict[str, Any]]) -> str:
    """TASK with the list before the issue: whatever an issue says, it stands below ours."""
    first, _, issue = task.partition("\n")
    lines = []
    for row in rows:
        place = code(f"{row['path']}:{row['line']}")
        lines.append(f"- {place}: {code(row['was'])} became {code(row['now'])}")
    head = ["", "# Breaks that the change's own tests did not notice", "", *lines, "", "# The issue", ""]
    return "\n".join([first, *head, issue])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--task", required=True, type=Path)
    args = parser.parse_args()
    verify.check_jail(args.repo)
    try:
        rows = find(args.repo, load_target(args.target))
    except Exception as error:  # it only helps the reviewer, who can do without
        show(str(error), f"--- the breaks: {type(error).__name__}")
        rows = []
    # The reviewer may never read a broken line as the change.
    if git("diff", "--name-only", cwd=args.repo):
        stop("The reviewer did not start: a break was left in the checkout.")
    print(f"{len(rows)} breaks that no test noticed")
    if rows:
        args.task.write_text(told(args.task.read_text("utf-8"), rows), "utf-8")


if __name__ == "__main__":
    main()
