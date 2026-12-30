"""Start a run for each issue the owner labelled and, with --answers, again when the owner answers a run that stopped.

    python -m factory.watch --target NAME [--answers] [--start]

It reads issues and starts the Factory workflow, nothing else. Without --start it only prints what it would start. A
label or an answer counts when the owner gave it, and only for the text the issue had then: a title or body changed
later needs a new one.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import Any

from factory.common import API, GitHub, load_target
from factory.report import MARK, STOPPED

LABEL = "factory"
NEVER = "no-factory"
RUNS_A_DAY = 5
ANSWER_DAYS = 7
BUDGET_USD = 5
WORKFLOW = "factory.yml"


def run_name(target: str, issue: int) -> str:
    """How the Factory workflow names its run; a dry run has more text behind it."""
    return f"Factory: {target} issue {issue}"


def ago(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def labels(issue: dict[str, Any]) -> set[str]:
    return {row["name"] for row in issue["labels"]}


def by(row: dict[str, Any], key: str, owner: str) -> bool:
    """Whether the owner did it in person, not an app in the owner's name."""
    return (row.get(key) or {}).get("login") == owner and not row.get("performed_via_github_app")


def labelled(events: list[dict[str, Any]], owner: str) -> str | None:
    """When the owner set the label last. None when somebody else, an app or an issue form set it."""
    ours = [e for e in events if e["event"] == "labeled" and e["label"]["name"] == LABEL]
    return ours[-1]["created_at"] if ours and by(ours[-1], "actor", owner) else None


def answered(comments: list[dict[str, Any]], owner: str, app: str) -> str | None:
    """When the owner last wrote after a run that stopped. None when the last run did not stop, or nobody answered."""
    runs = [i for i, c in enumerate(comments) if by_app(c, app)]
    if not runs or STOPPED not in comments[runs[-1]]["body"]:
        return None
    return max((c["created_at"] for c in comments[runs[-1] + 1 :] if by(c, "user", owner)), default=None)


def by_app(comment: dict[str, Any], app: str) -> bool:
    return (comment.get("user") or {}).get("login") == app and MARK in (comment["body"] or "")


def why_not(
    issue: dict[str, Any], events: list[dict[str, Any]], comments: list[dict[str, Any]], edited: str | None,
    runs: list[dict[str, Any]], name: str, target: dict[str, Any], answers: bool,
) -> str:  # fmt: skip
    """Why this issue does not start, or an empty string. GitHub's times are UTC text and sort as text."""
    if NEVER in labels(issue):
        return f"it has the label {NEVER}"
    label = labelled(events, target["owner"]) if LABEL in labels(issue) else None
    answer = answered(comments, target["owner"], target["app_login"]) if answers else None
    if label is None and answer is None:
        return "no label by the owner" + (", and no answer by the owner to a run that stopped" if answers else "")
    at = max(label or "", answer or "")
    if at <= issue["created_at"]:
        return "the label came with the issue"
    renamed = max((e["created_at"] for e in events if e["event"] == "renamed"), default="")
    if max(edited or "", renamed) >= at:
        return "its text changed after the label or the answer"
    if any(r["display_title"] == run_name(name, issue["number"]) and r["created_at"] >= at for r in runs):
        return "a run has started since"
    return ""


def last_edit(repo: str, number: int, token: str) -> str | None:
    """When the body was changed last. Only GitHub's GraphQL API tells."""
    owner, name = repo.split("/")
    ask = "query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){issue(number:$n){lastEditedAt}}}"
    request = urllib.request.Request(
        f"{API}/graphql",
        data=json.dumps({"query": ask, "variables": {"o": owner, "r": name, "n": number}}).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": "factory"},
    )
    with urllib.request.urlopen(request, timeout=30) as answer:
        said = json.loads(answer.read())
    if said.get("errors"):
        raise RuntimeError(f"GitHub did not say when issue {number} was edited")
    return said["data"]["repository"]["issue"]["lastEditedAt"]


def candidates(issues: GitHub, owner: str, answers: bool) -> list[dict[str, Any]]:
    """The open issues with the label and, with ANSWERS, those the owner wrote on in the last days. Oldest first."""
    recent = issues.pages(f"issues/comments?since={ago(ANSWER_DAYS)}") if answers else []
    wrote = {int(c["issue_url"].rsplit("/", 1)[1]) for c in recent if by(c, "user", owner)}
    rows = issues.pages("issues?state=open&sort=created&direction=asc")
    return [r for r in rows if "pull_request" not in r and (r["number"] in wrote or LABEL in labels(r))]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--answers", action="store_true", help="an answer to a run that stopped starts one too")
    parser.add_argument("--start", action="store_true")
    args = parser.parse_args()
    target, token = load_target(args.target), os.environ["GITHUB_TOKEN"]
    issues, factory = GitHub(target["repo"], token), GitHub(os.environ["GITHUB_REPOSITORY"], token)
    answer = factory.call("GET", f"actions/workflows/{WORKFLOW}/runs?per_page=100")
    runs = answer["workflow_runs"]
    left = RUNS_A_DAY - sum(r["created_at"] >= ago(1) for r in runs)
    for issue in candidates(issues, target["owner"], args.answers):
        number = issue["number"]
        try:
            events, comments = issues.pages(f"issues/{number}/events"), issues.pages(f"issues/{number}/comments")
            edited = last_edit(target["repo"], number, token)
        except (OSError, RuntimeError) as error:
            # One issue that cannot be read, such as one with thousands of comments, does not hold up the others.
            print(f"issue {number}: not started, it could not be read: {error}")
            continue
        stop = why_not(issue, events, comments, edited, runs, args.target, target, args.answers)
        if not stop and left < 1:
            stop = f"{RUNS_A_DAY} runs in the last 24 hours, it waits"
        if stop:
            print(f"issue {number}: not started, {stop}")
            continue
        left -= 1
        print(f"issue {number}: {'started' if args.start else 'would start'}")
        if args.start:
            inputs = {"target": args.target, "issue": str(number), "dry_run": "false", "budget_usd": str(BUDGET_USD)}
            factory.call("POST", f"actions/workflows/{WORKFLOW}/dispatches", {"ref": "main", "inputs": inputs})


if __name__ == "__main__":
    main()
