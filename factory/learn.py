"""What the owner says about a change after its run: they refused it, or found a bug once it was merged.

    python -m factory.learn watch --target NAME [--start]
    python -m factory.learn gather --target NAME (--pull N | --from-run ID [--old DIR]) --out DIR
    python -m factory.learn propose --target NAME --file lessons.json --about about.json --run-id ID --run-url URL

"watch" looks for these and starts learn.yml for each new one; without --start it only prints them. "gather" writes what
the lessons agent reads, and refuses anything that is not one of these three:

- a pull request of the factory that the owner closed without a merge, with the owner's comments on it;
- a merged one on which the owner wrote afterwards "Bug: what is wrong", or "Bug #70" for an issue that says it;
- a run that the owner refused at its approval, with the comment they gave there.

Without words of the owner nothing starts: why they refused would be a guess. "propose" opens a draft pull request here,
as after a run. Merging it is accepting the lessons.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from factory import intake, lessons, publish
from factory.common import GitHub, GitHubError, branch_for, load_target, set_output, stop, visible, write_json
from factory.watch import WORKFLOW, ago, by, run_name

REFUSED, LATE = "refused", "late"
SAYS_BUG = re.compile(r"\s*(?:bug|באג)\s*[:#]", re.IGNORECASE)
NAMES_ISSUE = re.compile(r"(?:#|/issues/)(\d{1,9})\b")
DAYS = 7
QUIET_MINUTES = 10  # after the owner's last word, for a second comment
RUNS_A_DAY = 5
BUDGET_USD = 0.25
MAX_BUGS = 3
MAX_WORDS = 6_000
LEARN = "learn.yml"


class Signal(NamedTuple):
    kind: str
    source: str  # "pull 59" or "run 123"
    issue: int
    at: str  # when the owner last said something about it
    words: list[str]


class NoSignal(Exception):
    """Why there is nothing to learn from here."""


def learn_name(target: str, source: str) -> str:
    """How learn.yml names its run."""
    return f"Learn: {target} {source}"


def issue_of(pull: dict[str, Any], target: dict[str, Any]) -> int | None:
    """The issue a pull request of the factory is for. None for any other pull request."""
    head = pull["head"]
    match = re.fullmatch(branch_for(0).replace("0", r"(\d+)"), head["ref"])
    ours = (pull.get("user") or {}).get("login") == target["app_login"]
    ours = ours and (head.get("repo") or {}).get("full_name") == target["repo"]
    return int(match[1]) if match and ours else None


def said(api: GitHub, number: int, owner: str) -> list[tuple[str, str]]:
    """When and what the owner wrote on a pull request: comments, remarks on a line, and reviews. Oldest first."""
    rows = [(c["created_at"], c["body"] or "") for c in api.pages(f"issues/{number}/comments") if by(c, "user", owner)]
    for c in api.pages(f"pulls/{number}/comments"):
        if by(c, "user", owner):
            rows.append((c["created_at"], f"On {c['path']}: {c['body'] or ''}"))
    for r in api.pages(f"pulls/{number}/reviews"):
        if by(r, "user", owner) and r.get("submitted_at"):
            rows.append((r["submitted_at"], r["body"] or ""))
    return sorted(row for row in rows if row[1].strip())


def from_pull(api: GitHub, number: int, target: dict[str, Any]) -> Signal:
    pull, owner = api.call("GET", f"pulls/{number}"), target["owner"]
    issue = issue_of(pull, target)
    if issue is None:
        raise NoSignal("it is not a pull request of the factory")
    if pull["state"] != "closed":
        raise NoSignal("it is still open")
    rows = said(api, number, owner)
    if merged := pull["merged_at"]:
        rows = [(at, text) for at, text in rows if at > merged and SAYS_BUG.match(text)]
        if not rows:
            raise NoSignal('it is merged, and the owner wrote no "Bug: ..." on it since')
        return Signal(LATE, f"pull {number}", issue, rows[-1][0], [text for _, text in rows])
    if (api.call("GET", f"issues/{number}").get("closed_by") or {}).get("login") != owner:
        raise NoSignal("somebody else than the owner closed it")
    if not rows:
        raise NoSignal("the owner closed it and did not say why: a comment on it is enough")
    return Signal(REFUSED, f"pull {number}", issue, max(pull["closed_at"], rows[-1][0]), [text for _, text in rows])


def from_run(lab: GitHub, number: int, name: str, target: dict[str, Any]) -> Signal:
    run = lab.call("GET", f"actions/runs/{number}")
    title = re.fullmatch(re.escape(run_name(name, 0)).removesuffix("0") + r"(\d+)", run["display_title"])
    if not title or run["path"].partition("@")[0] != f".github/workflows/{WORKFLOW}":
        raise NoSignal(f"it is not a real run of the factory on {name}")
    words = []
    for row in lab.call("GET", f"actions/runs/{number}/approvals"):
        places = [place["name"] for place in row["environments"]]
        if row["state"] == "rejected" and "publish" in places and by(row, "user", target["owner"]):
            words.append(row["comment"] or "")
    if not words:
        raise NoSignal("the owner did not refuse it")
    if not any(text.strip() for text in words):
        raise NoSignal("the owner refused it and did not say why")
    return Signal(REFUSED, f"run {number}", int(title[1]), run["updated_at"], [t for t in words if t.strip()])


def why_not(signal: Signal, name: str, runs: list[dict[str, Any]], now: datetime) -> str:
    """Why nothing starts for it now, or an empty string. GitHub's times are UTC text and sort as text."""
    if signal.at < (now - timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ"):
        return f"the owner's last word on it is older than {DAYS} days"
    if any(r["display_title"] == learn_name(name, signal.source) and r["created_at"] >= signal.at for r in runs):
        return "a run has started since"
    if signal.at > (now - timedelta(minutes=QUIET_MINUTES)).strftime("%Y-%m-%dT%H:%M:%SZ"):
        return f"it waits for {QUIET_MINUTES} minutes without another word of the owner"
    return ""


def watch(name: str, target: dict[str, Any], api: GitHub, lab: GitHub, start: bool) -> None:
    # GitHub does not know a workflow that has never been on the main branch.
    runs = (lab.find(f"actions/workflows/{LEARN}/runs?per_page=100") or {"workflow_runs": []})["workflow_runs"]
    left = RUNS_A_DAY - sum(r["created_at"] >= ago(1) for r in runs)
    since = ago(DAYS)
    pulls = api.call("GET", "pulls?state=closed&sort=updated&direction=desc&per_page=100")
    looks = [
        (f"pull {p['number']}", lambda n=p["number"]: from_pull(api, n, target))
        for p in pulls
        if p["updated_at"] >= since and issue_of(p, target) is not None
    ]
    looks += [
        (f"run {r['id']}", lambda n=r["id"]: from_run(lab, n, name, target))
        for r in lab.call("GET", f"actions/workflows/{WORKFLOW}/runs?per_page=100")["workflow_runs"]
        if r["updated_at"] >= since and r["status"] == "completed" and r["conclusion"] != "success"
    ]
    for source, look in looks:
        try:
            signal = look()
        except (NoSignal, GitHubError, RuntimeError) as error:
            print(f"{source}: nothing to learn, {error}")
            continue
        why = why_not(signal, name, runs, datetime.now(UTC))
        if not why and left < 1:
            why = f"{RUNS_A_DAY} runs in the last 24 hours, it waits"
        if why:
            print(f"{source}: not started, {why}")
            continue
        left -= 1
        print(f"{source}: {'started' if start else 'would start'} ({signal.kind})")
        if start:
            kind, number = source.split()
            inputs = {"target": name, kind: number, "budget_usd": str(BUDGET_USD)}
            lab.call("POST", f"actions/workflows/{LEARN}/dispatches", {"ref": "main", "inputs": inputs})


def bugs(api: GitHub, signal: Signal) -> list[dict[str, Any]]:
    """The issues the owner names for a late bug. Anybody may have written them: they are data."""
    numbers = dict.fromkeys(int(n) for text in signal.words for n in NAMES_ISSUE.findall(text))
    found = []
    for number in [n for n in numbers if n != signal.issue][:MAX_BUGS]:
        issue = api.find(f"issues/{number}")
        if issue and "pull_request" not in issue:
            body = visible(issue["body"] or "")[:MAX_WORDS]
            found.append({"number": number, "title": visible(issue["title"]), "body": body})
    return found


def change_of_pull(api: GitHub, number: int) -> tuple[str, str]:
    """The base commit and the diff of the factory's own commit, without what the owner added to the branch."""
    first = api.pages(f"pulls/{number}/commits")[0]
    return first["parents"][0]["sha"], api.call("GET", f"commits/{first['sha']}", accept="application/vnd.github.diff")


def gather(signal: Signal, target: dict[str, Any], api: GitHub, old: Path | None, out: Path) -> None:
    """Folders named as the artifacts of a run, for agent.yml: intake, coder and, from who found it, reviewer."""
    for name in ("intake", "coder", "reviewer"):
        (out / name).mkdir(parents=True, exist_ok=True)
    patch, number = out / "coder/change.patch", int(signal.source.split()[1])
    if signal.source.startswith("pull"):
        base, diff = change_of_pull(api, number)
        patch.write_text(diff, "utf-8")
        opened = api.call("GET", f"pulls/{number}")["created_at"]
        comments = [c for c in api.pages(f"issues/{signal.issue}/comments") if c["created_at"] < opened]
        rows = intake.talk(comments, target["owner"], target["app_login"])
        task = intake.task_text(api.call("GET", f"issues/{signal.issue}"), rows)
    else:
        # The files of the run itself: nothing of it is on GitHub's branches. They are gone after 90 days.
        if old is None or not (old / "run.json").exists():
            raise NoSignal("the files of that run are gone")
        chosen, run = publish.published_change(old), publish.read(old / "run.json")
        if publish.about("verify.json", chosen).get("ok") is not True or run["issue"] != signal.issue:
            raise NoSignal("that run had no change to publish")
        shutil.copyfile(chosen / "change.patch", patch)
        base, task = run["base_sha"], (old / "task.md").read_text("utf-8")
    (out / "intake/task.md").write_text(task, "utf-8")
    write_json(out / "intake/run.json", {"issue": signal.issue, "base_sha": base})
    words = [visible(text)[:MAX_WORDS] for text in signal.words[-10:]]
    late = bugs(api, signal) if signal.kind == LATE else []
    write_json(out / "reviewer/owner.json", signal._asdict() | {"words": words, "bugs": late})
    set_output(repo=target["repo"], python=target["python"], sha=base)


def because(about: dict[str, Any], repo: str, lab: str) -> str:
    """The first sentence of the lessons pull request."""
    kind, number = about["source"].split()
    where = f"https://github.com/{repo}/pull/{number}"
    if kind == "run":
        where = f"https://github.com/{lab}/actions/runs/{number}"
    what = "you refused this change" if about["kind"] == REFUSED else "you reported a bug after this change was merged"
    return f"Proposed because {what}: {where}."


def run_job() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["watch", "gather", "propose"])
    parser.add_argument("--target", required=True)
    parser.add_argument("--start", action="store_true")
    parser.add_argument("--pull", default="")
    parser.add_argument("--from-run", default="")
    for name in ("--old", "--out", "--file", "--about"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--run-id")
    parser.add_argument("--run-url")
    args = parser.parse_args()
    target, token = load_target(args.target), os.environ["GITHUB_TOKEN"]
    api, lab = GitHub(target["repo"], token), GitHub(os.environ["GITHUB_REPOSITORY"], token)
    if args.step == "watch":
        watch(args.target, target, api, lab, args.start)
    elif args.step == "gather":
        if bool(args.pull) == bool(args.from_run) or not (args.pull or args.from_run).isdecimal():
            stop("Not started: give the number of one pull request or the id of one run.")
        try:
            if args.pull:
                signal = from_pull(api, int(args.pull), target)
            else:
                signal = from_run(lab, int(args.from_run), args.target, target)
            gather(signal, target, api, args.old, args.out)
        except NoSignal as error:
            stop(f"Not started, nothing was spent: {error}.")
    else:
        found, about = publish.read(args.file), publish.read(args.about)
        why = because(about, target["repo"], lab.repo)
        where = lessons.propose(lab, args.target, found, str(about["issue"]), args.run_id, args.run_url, why)
        print(where)
        if page := os.environ.get("GITHUB_STEP_SUMMARY"):
            Path(page).write_text(f"# Lessons for you to accept or refuse\n\n{where}\n", "utf-8")


def main() -> None:
    try:
        run_job()
    except GitHubError as error:
        stop(f"Not finished: {error}.")


if __name__ == "__main__":
    main()
