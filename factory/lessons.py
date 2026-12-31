"""After publishing: propose the lessons as a draft pull request to this repository. Merging it is accepting them.

    python -m factory.lessons --target NAME --file lessons.json --expect DIGEST --run-url URL --run-id ID --issue N

It writes one file, targets/NAME.lessons.md, on a new branch, and never merges. agent/run.sh gives that file to the
agents of later runs, so a lesson that nobody read must not get into it: its text began with a public issue.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from factory import report
from factory.common import ROOT, GitHub

HEADER = "# Lessons from earlier runs\n\nThe owner accepted each of these. Follow them.\n\n"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


def with_lessons(old: str, lessons: list[dict[str, Any]]) -> str:
    rows = "".join(f"- {report.line(row['lesson'], 400)}\n" for row in lessons)
    return (old.rstrip("\n") + "\n" if old.strip() else HEADER) + rows


def body(found: dict[str, Any], target: str, issue: str, run_url: str, why: str = "") -> str:
    why = why or f"Proposed after the run on {target} issue {issue}."
    return "\n".join(
        [
            f"{why} Merge to accept, close to refuse. To accept only some, delete the other lines first.",
            "",
            *report.lessons(found),
            "",
            f"An agent wrote these from a public issue, and every later agent will follow them. Read each one as an "
            f"instruction. [Run]({run_url})",
        ]
    )


def propose(
    api: GitHub, target: str, found: dict[str, Any], issue: str, run_id: str, run_url: str, why: str = ""
) -> str:
    """The address of the pull request, or of the page that opens it when Actions may not open one here."""
    path, branch = f"targets/{target}.lessons.md", f"lessons/issue-{issue}-run-{run_id}"
    head = api.call("GET", "git/ref/heads/main")["object"]["sha"]
    known = {row["path"]: row["sha"] for row in api.call("GET", f"contents/targets?ref={head}")}
    old = ""
    if path in known:
        old = base64.b64decode(api.call("GET", f"contents/{path}?ref={head}")["content"]).decode()
    title = f"Lessons from {target} issue {issue}"
    api.call("POST", "git/refs", {"ref": f"refs/heads/{branch}", "sha": head})
    text = base64.b64encode(with_lessons(old, found["lessons"]).encode()).decode()
    api.call(
        "PUT",
        f"contents/{path}",
        {"message": title, "content": text, "branch": branch, **({"sha": known[path]} if path in known else {})},
    )
    pull = {
        "title": title,
        "body": body(found, target, issue, run_url, why),
        "head": branch,
        "base": "main",
        "draft": True,
    }
    try:
        return api.call("POST", "pulls", pull)["html_url"]
    except RuntimeError as error:
        if "answered 403" not in str(error):
            raise
        return f"https://github.com/{api.repo}/compare/main...{branch}?expand=1"


def main() -> None:
    parser = argparse.ArgumentParser()
    for name in ("--target", "--expect", "--run-url", "--run-id", "--issue"):
        parser.add_argument(name, required=True)
    parser.add_argument("--file", required=True, type=Path)
    args = parser.parse_args()
    if not (ROOT / "targets" / f"{args.target}.json").exists():
        raise SystemExit("No such target.")
    if not args.expect or digest(args.file) != args.expect:
        raise SystemExit("Not proposed: these are not the lessons the preview showed.")
    found = json.loads(args.file.read_text("utf-8"))
    if not found["lessons"]:
        print("No lessons.")
        return
    api = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
    where = propose(api, args.target, found, args.issue, args.run_id, args.run_url)
    print(where)
    if page := os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(page).write_text(f"# Lessons for you to accept or refuse\n\n{where}\n", "utf-8")


if __name__ == "__main__":
    main()
