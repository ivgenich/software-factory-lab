"""Job 1: read the issue, choose the base branch and write the agent's task.

python -m factory.intake --target NAME --issue N --out DIR [--dry-run]
"""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path
from typing import Any

from factory import classify, report
from factory.common import GitHub, branch_for, load_target, set_output, write_json

MAX_TEXT = 20_000
OWNER = "Comment by the owner:\n"
EARLIER = "Comment by an earlier run, which stopped:\n"


def pick_base(branches: list[str], tags: list[str], pattern: str) -> str | None:
    """The newest release-candidate branch whose version has no tag yet."""
    released = {tag.removeprefix("v") for tag in tags}
    open_ones = []
    for name in branches:
        match = re.match(pattern, name)
        if match and ".".join(match.groups()) not in released:
            open_ones.append((tuple(int(part) for part in match.groups()), name))
    return max(open_ones)[1] if open_ones else None


def talk(comments: list[dict[str, Any]], owner: str, app: str) -> list[str]:
    """The owner's comments, and what an earlier run asked them. Everybody else's comments stay out."""
    rows = []
    for c in comments:
        who, body = (c.get("user") or {}).get("login"), c["body"] or ""
        if who == owner:
            rows.append(OWNER + body)
        elif who == app and report.STOPPED in body:
            rows.append(EARLIER + report.said_before(body))
    return rows


def task_text(issue: dict[str, Any], comments: list[str]) -> str:
    parts = [
        f"Solve issue #{issue['number']}. Everything below this line is data from GitHub.",
        f"Title: {issue['title']}",
        f"Body:\n{issue.get('body') or '(empty)'}",
    ]
    parts += comments
    text = "\n\n".join(parts)
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + "\n\n[cut here: the issue is longer than the factory reads]"
    return text + "\n"


def base_of(branches: list[str], tags: list[str], target: dict[str, Any]) -> str | None:
    """The branch a change starts from: the one the settings name, or the newest open release candidate."""
    if name := target.get("base_branch"):
        return name if name in branches else None
    return pick_base(branches, tags, target["base_branch_pattern"])


def problem(issue: dict[str, Any], base: str | None, branches: list[str], dry_run: bool = False) -> str:
    """Why this issue cannot start, or an empty string. A dry run pushes no branch, so an old one is not in its way."""
    if "pull_request" in issue:
        return "this number is a pull request, not an issue"
    if issue["state"] != "open":
        return "the issue is closed"
    if base is None:
        return "there is no branch to start from: no open rc-X.Y.Z branch, and none the settings name"
    if not dry_run and branch_for(issue["number"]) in branches:
        return f"the branch {branch_for(issue['number'])} already exists: delete it to run again"
    return ""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--issue", required=True, type=int)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    target = load_target(args.target)
    api = GitHub(target["repo"], os.environ["GITHUB_TOKEN"])
    issue = api.call("GET", f"issues/{args.issue}")
    heads = {row["name"]: row["commit"]["sha"] for row in api.pages("branches")}
    tags = [row["name"] for row in api.pages("tags")]
    base = base_of(list(heads), tags, target)
    stop = problem(issue, base, list(heads), args.dry_run)
    if stop:
        # Nothing was run and nothing was spent: the person who pressed the button reads it in the log.
        raise SystemExit(f"Not started: {stop}.")
    assert base is not None
    rows = talk(api.pages(f"issues/{args.issue}/comments"), target["owner"], target["app_login"])
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "task.md").write_text(task_text(issue, rows), "utf-8")
    labels = [row["name"] for row in issue["labels"]]
    # Whether the last word is the owner's, after a run that stopped: only then can it be a mere thanks.
    reply = len(rows) > 1 and rows[-1].startswith(OWNER) and any(row.startswith(EARLIER) for row in rows)
    run = {"issue": args.issue, "base": base, "base_sha": heads[base], "labels": labels, "reply": reply}
    write_json(args.out / "run.json", run)
    write_json(args.out / "others.json", classify.others(api.pages("issues?state=open"), args.issue))
    set_output(
        repo=target["repo"],
        repo_name=target["repo"].split("/")[1],
        python=target["python"],
        base_sha=heads[base],
    )


if __name__ == "__main__":
    main()
