"""Start a run for each issue the owner labelled. It reads issues and starts the Factory workflow, nothing else.

    python -m factory.watch --target NAME [--start]

Without --start it only prints what it would start. A label counts when the owner set it, and only for the text the
issue had then: a title or body changed later needs the label again.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import Any

from factory.common import API, GitHub, load_target

LABEL = "factory"
RUNS_A_DAY = 5
BUDGET_USD = 3
WORKFLOW = "factory.yml"


def run_name(target: str, issue: int) -> str:
    """How the Factory workflow names its run; a dry run has more text behind it."""
    return f"Factory: {target} issue {issue}"


def labelled(events: list[dict[str, Any]], owner: str) -> str | None:
    """When the owner set the label last. None when somebody else, an app or an issue form set it."""
    ours = [e for e in events if e["event"] == "labeled" and e["label"]["name"] == LABEL]
    if not ours or ours[-1].get("performed_via_github_app") or (ours[-1].get("actor") or {}).get("login") != owner:
        return None
    return ours[-1]["created_at"]


def why_not(
    issue: dict[str, Any], events: list[dict[str, Any]], edited: str | None, runs: list[dict[str, Any]], target: str,
    owner: str,
) -> str:  # fmt: skip
    """Why this labelled issue does not start, or an empty string. GitHub's times are UTC text and sort as text."""
    at = labelled(events, owner)
    if at is None:
        return "the owner did not set the label"
    if at <= issue["created_at"]:
        return "the label came with the issue"
    renamed = max((e["created_at"] for e in events if e["event"] == "renamed"), default="")
    if max(edited or "", renamed) >= at:
        return "its text changed after the label"
    name = run_name(target, issue["number"])
    if any(r["display_title"] == name and r["created_at"] >= at for r in runs):
        return "a run has started since the label"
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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--start", action="store_true")
    args = parser.parse_args()
    target, token = load_target(args.target), os.environ["GITHUB_TOKEN"]
    issues, factory = GitHub(target["repo"], token), GitHub(os.environ["GITHUB_REPOSITORY"], token)
    answer = factory.call("GET", f"actions/workflows/{WORKFLOW}/runs?per_page=100")
    runs = answer["workflow_runs"]
    day_ago = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    left = RUNS_A_DAY - sum(r["created_at"] >= day_ago for r in runs)
    for issue in issues.pages(f"issues?state=open&labels={LABEL}&sort=created&direction=asc"):
        number = issue["number"]
        if "pull_request" in issue:
            continue
        events = issues.pages(f"issues/{number}/events")
        stop = why_not(issue, events, last_edit(target["repo"], number, token), runs, args.target, target["owner"])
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
