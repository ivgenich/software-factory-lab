"""Tell the owner that a run nobody watched has failed: an issue in the factory's own repository.

    python -m factory.tell

GitHub mails only the person who started a run. watch.yml starts runs with the workflow's own token, so for those it
mails nobody. The issue names the run and the jobs that failed. It says nothing of what an agent wrote.
"""

from __future__ import annotations

import os
from typing import Any

from factory.common import GitHub, GitHubError, stop

FAILED = ("failure", "timed_out")


def refused(approvals: list[dict[str, Any]]) -> bool:
    """A refused approval also ends a run as failed, and who refused it knows."""
    return any(row["state"] == "rejected" for row in approvals)


def words(run: dict[str, Any], jobs: list[dict[str, Any]], owner: str) -> dict[str, str]:
    names = ", ".join(f"`{job['name']}`" for job in jobs if job["conclusion"] in FAILED) or "see the run"
    return {
        "title": f"Run failed: {run['display_title']}",
        "body": f"@{owner} This run was started by `watch.yml`, not by you, and it failed.\n\n"
        f"- Run: {run['html_url']}\n- Jobs that failed: {names}\n\n"
        "The reason is on the run's page. This run has used up the label or the comment that started it: to try again, "
        "take the label `factory` off the issue and set it again, or write a new comment. Close this issue when you "
        "have read it.\n",
    }


def tell(lab: GitHub, number: str, owner: str) -> str:
    """The address of the new issue, or an empty string when there is nothing to tell."""
    if refused(lab.call("GET", f"actions/runs/{number}/approvals")):
        return ""
    jobs = lab.call("GET", f"actions/runs/{number}/jobs?per_page=100")["jobs"]
    return lab.call("POST", "issues", words(lab.call("GET", f"actions/runs/{number}"), jobs, owner))["html_url"]


def main() -> None:
    lab = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
    try:
        url = tell(lab, os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_REPOSITORY_OWNER"])
    except GitHubError as error:
        stop(f"The owner was not told that this run failed: {error}. Are issues turned on in this repository?")
    print(f"Told the owner: {url}" if url else "Nothing to tell: the owner refused this run.")


if __name__ == "__main__":
    main()
