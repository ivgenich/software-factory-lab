"""Job 4: the only job that can write to the target repository. It runs no code from the patch.

    python -m factory.publish --target NAME --run DIR --repo DIR --run-url URL [--dry-run [--ask] | --expect DIGEST]

DIR of --run holds run.json, and as far as the run got: classify.json, triage.json, result.json, change.patch,
verify.json, review.json, proof.json, release-note.json, lessons.json, and the files of the repair in repair/. The
repair is published when it passed everything, otherwise the first change. Every run ends in one of five outcomes: see
OUTCOMES. A pull request is opened only for CHECKS_PASSED and NEEDS_REVIEW, and none after a review that failed or is
missing. With --dry-run (the preview job) it shows what would be posted and gives a digest of those files. With --ask,
for a run that can publish, it also shows the approval code. The real run gets that digest, refuses files the owner did
not see, and writes nothing unless GitHub says that the owner approved with that code.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
from pathlib import Path
from typing import Any, NamedTuple

from factory import gate, intake, lessons, report
from factory.common import GitHub, GitHubError, branch_for, git, load_target, set_output, sha256, stop
from factory.review import BLOCKED, REVIEW_FAILED, judged


def read(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def about(name: str, folder: Path, patch: Path | None = None) -> dict[str, Any]:
    """What a file says about the patch in its FOLDER, or about PATCH. Nothing when it judged another one.

    After "Re-run failed jobs" the files of an earlier attempt can lie beside a new patch.
    """
    found = read(folder / name)
    seen = sha256(patch or folder / "change.patch")
    return found if seen and found.get("patch_sha256") == seen else {}


def pick(run: Path) -> Path:
    """The folder of the change to publish: the repair when it is done and passed, else the first one."""
    repair = run / "repair"
    first = sha256(run / "change.patch")
    ours = first is not None and read(repair / "cost.json").get("repairs") == first
    good = ours and about("verify.json", repair).get("ok") is True
    good = good and read(repair / "result.json").get("status") == "done"
    return repair if good else run


def published_change(run: Path) -> Path:
    """The folder of the change that is meant for the owner: without findings there was nothing to repair."""
    return pick(run) if judged(about("review.json", run))[0] == BLOCKED else run


def total_cost(run: Path) -> tuple[float | None, list[str]]:
    """What the agents that ran cost together, None when nobody knows, and the ones that gave no cost."""
    names = {
        "classify.json": "the classifier",
        "triage.json": "triage",
        "cost.json": "the coder",
        "review.json": "the reviewer",
        "repair/cost.json": "the repair",
        "release-note.json": "the release note",
        "lessons.json": "the lessons",
    }
    costs = {who: read(run / name).get("cost_usd") for name, who in names.items() if (run / name).exists()}
    known = [cost for cost in costs.values() if cost is not None]
    return (sum(known) if known else None), [who for who, cost in costs.items() if cost is None]


def answered(run: Path, chosen: Path) -> dict[str, Any]:
    """The coder's answer, or that of the station that stopped the issue before the coder started."""
    kind = read(run / "classify.json")
    if not (chosen / "result.json").exists() and kind.get("kind") in ("duplicate", "thanks"):
        return {"status": kind["kind"], "question": kind["reason"], "original": kind["duplicate_of"]}
    triage = read(run / "triage.json")
    if not (chosen / "result.json").exists() and triage.get("decision") in ("needs_info", "no_change"):
        return {"status": triage["decision"], "question": triage.get("question") or triage.get("reason")}
    return read(chosen / "result.json") or {"ended": read(chosen / "cost.json").get("ended")}


# How a run can end. None of these says that a change is right.
OUTCOMES = {
    report.CHECKS_PASSED: "the gate, a test that failed on the old code, the target's checks and the review all passed",
    report.NEEDS_REVIEW: "there is a change that passed, and something about it that a person has to decide",
    "UNABLE_TO_FIX": "an agent worked, and its change is not one that passes",
    "NOTHING_TO_FIX": "the issue asks for no change: a duplicate, already fixed, a question, thanks",
    "NOT_FINISHED": "the run stopped before there was a verdict; that says nothing about the issue or a change",
}
# How the coder ended without an answer: a fixed word for it, and what the owner reads.
ENDED = {
    "error_max_budget_usd": (
        "budget",
        "The agent used up its share of the budget. Start again with a higher `budget_usd`.",
    ),
    "error_max_turns": ("turns", "The agent reached its limit of turns."),
    "no_answer": (
        "no_answer",
        "The agent left no readable answer, for example because its time was up. Its job's log says more.",
    ),
    "success": ("no_answer", "The agent ended without an answer in the form it was asked for."),
    None: ("agent_job", "The agent's job did not run to its end: the machine or an install failed, or it was stopped."),
}


class Decision(NamedTuple):
    """The action is "pr", "stop" or, when there is nothing to say, "none". The reasons are fixed words of ours."""

    action: str
    first: str
    detail: str
    outcome: str
    reasons: list[str]


def ended(outcome: str, reasons: list[str], action: str, first: str, detail: str = "") -> Decision:
    return Decision(action, f"{outcome}: {first}", detail, outcome, reasons)


NO_PROOF = "no changed test fails on the old code and passes twice on the new code, so nothing proves the change"
STAYED_NEW = (
    "the fix may be right all the same, if it is in {}: the proof puts only code back to its old state, so the tests "
    "ran with the new version there both times. Add the ending of that file to `code_suffixes` in the target's "
    "settings, beside the ones it has (`.py` when it is missing), and start again"
)
STOPPED = "did not run to its end: it was stopped, ended in the middle or did not start"


def failed_verify(verify: dict[str, Any]) -> Decision:
    """A change that did not pass. What was stopped or could not start is no failed test and no failed check."""
    failed: dict[str, list[str]] = {"checks": [], "tests": [], "no_proof": []}
    stopped = []
    for row in verify.get("checks", []):
        if row.get("ended") is False:
            stopped.append(f"- {report.code(row['command'])} {STOPPED}")
        elif not row["passed"]:
            failed["checks"].append(f"- {report.code(row['command'])} failed")
    for row in verify.get("proof", []):
        if row.get("new_code") == "not_finished":
            stopped.append(f"- {report.code(row['module'])} {STOPPED}")
        elif not row["passes_after"]:
            failed["tests"].append(f"- {report.code(row['module'])} fails on the new code")
    if report.proven(verify) == "none" and not stopped:
        failed["no_proof"].append(f"- {NO_PROOF}")
        if kept := verify.get("stayed_new"):
            names = ", ".join(report.code(path) for path in kept[:5]) + (", ..." if len(kept) > 5 else "")
            failed["no_proof"].append(f"- {STAYED_NEW.format(names)}")
    rows = [row for found in failed.values() for row in found]
    if stopped and not rows:
        first = "The factory made a change, but its checks did not run to their end."
        said = "No test and no check failed, so this says nothing certain about the change."
        return ended("NOT_FINISHED", ["checks_stopped"], "stop", first, "\n".join([*stopped, "", said]))
    first = "The factory made a change, but it did not pass the checks."
    reasons = [name for name, found in failed.items() if found]
    return ended("UNABLE_TO_FIX", reasons, "stop", first, "\n".join(rows + stopped))


def decide(
    result: dict[str, Any],
    verify: dict[str, Any],
    gate_problems: list[str],
    review: dict[str, Any],
    repaired: bool = False,
    stopped: str = "",
) -> Decision:
    """How the run ended and what is published. STOPPED is our word for what ended a run before its preview."""
    if stopped:
        return ended("NOT_FINISHED", [stopped], "none", "The run stopped before its preview.")
    status, said = result.get("status"), report.clean(result.get("question"))
    if status == "thanks":
        return ended("NOTHING_TO_FIX", ["thanks"], "none", "The owner's last comment only says thanks.")
    if status == "duplicate":
        same = f"This looks like the same problem as #{int(result['original'])}. The factory did not start on it."
        ask = "If it is not the same, say in a comment what is different."
        return ended("NOTHING_TO_FIX", ["duplicate"], "stop", same, f"{said}\n\n{ask}")
    if status == "needs_info":
        # Nothing is wrong and nothing is there to review: the next run goes on from the owner's answer.
        first = "The factory needs an answer before it can go on."
        return ended("NOT_FINISHED", ["needs_answer"], "stop", first, said)
    if status == "no_change":
        return ended("NOTHING_TO_FIX", ["no_change"], "stop", "The factory made no change.", said)
    if status != "done":
        other = ("agent_error", "The agent hit an error. Its job's log says which.")
        reason, why = ENDED.get(result.get("ended"), other)
        return ended("NOT_FINISHED", [reason], "stop", "The factory stopped before it had a result.", why)
    if gate_problems:
        rows = "\n".join(f"- {p}" for p in gate_problems)
        return ended("UNABLE_TO_FIX", ["gate"], "stop", "The factory made a change, but the gate refused it.", rows)
    if not verify:
        why = "That says nothing about the change. The log of the `verify` job says what went wrong."
        first = "The factory made a change, but its checks did not run to their end."
        return ended("NOT_FINISHED", ["verify_job"], "stop", first, why)
    if not verify.get("ok"):
        return failed_verify(verify)
    state, why = judged(review)
    if state == REVIEW_FAILED:
        again = 'The change below is NOT approved. "Re-run failed jobs" on this page starts the review again.'
        first = f"{REVIEW_FAILED}: the change passed the checks, but its review failed, so nothing is published."
        detail = f"What happened to the reviewer: {report.clean(why, 300)}.\n\n{again}"
        return ended("NOT_FINISHED", ["review"], "none", first, detail)
    needs = report.needs_review(review, repaired, verify, result)
    outcome = report.NEEDS_REVIEW if needs else report.CHECKS_PASSED
    return ended(outcome, list(needs), "pr", "The factory opened a draft pull request.", " ".join(needs.values()))


def same_change(api: GitHub, repo: Path, sha: str) -> bool:
    """Whether the commit SHA on GitHub is the one just made here, but for its time."""
    there = api.call("GET", f"git/commits/{sha}")
    tree, parent = git("rev-parse", "HEAD^{tree}", "HEAD^", cwd=repo).split()
    return there["tree"]["sha"] == tree and [p["sha"] for p in there["parents"]] == [parent]


def out_of_date(api: GitHub, issue: int, base: str, pattern: str) -> str:
    """What changed on GitHub since the run began and makes the pull request pointless, or an empty string."""
    if api.call("GET", f"issues/{issue}")["state"] != "open":
        return f"issue {issue} was closed in the meantime"
    if api.find(f"git/ref/heads/{base}") is None:
        return f"the branch {base} is gone"
    if intake.pick_base([base], [row["name"] for row in api.pages("tags")], pattern) is None:
        return f"the version of {base} was released in the meantime"
    return ""


def push(repo: Path, branch: str, message: str, api: GitHub) -> None:
    """Commit the index and push one new branch. Never forced, so an existing branch is never replaced.

    A branch that already holds this very change is from an earlier try of this job, which goes on from there.
    """
    env = {
        "PATH": os.environ["PATH"],
        "HOME": os.environ.get("HOME", "/tmp"),
        "TZ": "UTC",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }
    for role in ("AUTHOR", "COMMITTER"):
        env[f"GIT_{role}_NAME"] = os.environ["FACTORY_GIT_NAME"]
        env[f"GIT_{role}_EMAIL"] = os.environ["FACTORY_GIT_EMAIL"]
    if not env["GIT_AUTHOR_EMAIL"].endswith("@users.noreply.github.com"):
        raise SystemExit("FACTORY_GIT_EMAIL must be a GitHub noreply address")
    git("commit", "--no-verify", "-m", message, cwd=repo, env=env)
    there = api.find(f"git/ref/heads/{branch}")
    if there and not same_change(api, repo, there["object"]["sha"]):
        stop(f"Not published: the branch {branch} already exists with another change. Delete it to run again.")
    set_output(publication="unfinished")  # for the record, until there is a pull request
    if there:
        return
    # The token goes in the environment, not on the command line or into .git/config.
    basic = base64.b64encode(f"x-access-token:{api.token}".encode()).decode()
    env |= {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
        "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}",
    }
    try:
        git("push", f"https://github.com/{api.repo}.git", f"HEAD:refs/heads/{branch}", cwd=repo, env=env)
    except RuntimeError as error:
        stop(f"Not published: the push of {branch} to {api.repo} failed. {why_refused(str(error))} {error}")


def why_refused(said: str) -> str:
    """What the owner can do about a push that failed, from git's words about it."""
    again = 'Then use "Re-run failed jobs".'
    if re.search(r"GH013|GH006|rule violations|protected branch", said, re.IGNORECASE):
        return f"A rule of that repository forbids it: let the GitHub App create branches named factory/*. {again}"
    if re.search(r"\b403\b|denied|not granted|not accessible", said, re.IGNORECASE):
        return f"The GitHub App may not write there: it needs write access to contents, on that repository. {again}"
    return 'Nothing was opened. "Re-run failed jobs" tries again.'


SUMMARY_LIMIT = 900_000  # GitHub shows at most 1 MiB for one step


LABELS = {"bug": "bug", "feature": "enhancement", "question": "question", "duplicate": "duplicate"}


def new_labels(kind: str | None, now: list[str]) -> tuple[list[str], list[str]]:
    """(add, take off). Of bug and enhancement an issue keeps the one that fits; no other label is taken off."""
    label = LABELS.get(kind or "")
    if not label:
        return [], []
    wrong = {"bug": "enhancement", "enhancement": "bug"}.get(label)
    return [label] * (label not in now), [name for name in now if name == wrong]


def digest(run: Path) -> str:
    """One value for everything the pull request or the comment is made of."""
    total = hashlib.sha256()
    parts = ("result.json", "cost.json", "verify.json", "change.patch", "proof.json")
    single = ("run.json", "classify.json", "triage.json", "review.json", "release-note.json", "lessons.json")
    for name in (*single, *parts, *(f"repair/{part}" for part in parts)):
        path = run / name
        data = path.read_bytes() if path.exists() else b""
        total.update(f"{name} {path.exists()} {len(data)}\n".encode() + data)
    return total.hexdigest()


def needed(*names: str) -> list[str]:
    """The values of these environment variables. An empty or missing one ends the job."""
    if missing := [name for name in names if not os.environ.get(name)]:
        stop(f"Not published: the job has no {', '.join(missing)}.")
    return [os.environ[name] for name in names]


def approval_code(seen: str, target: dict[str, Any], run: dict[str, Any]) -> str:
    """What the owner approves with: a short code for these files, in this run, for this issue and base commit."""
    about = [seen, *needed("GITHUB_REPOSITORY", "GITHUB_RUN_ID"), target["repo"], int(run["issue"]), run["base_sha"]]
    found = hashlib.sha256(json.dumps(about).encode()).hexdigest()
    return "-".join((found[:4], found[4:8], found[8:12]))


def why_not_approved(row: Any, owner: str, code: str) -> str:
    """Why this entry of GitHub's list of approvals does not count, or an empty string. What is malformed never does."""
    row = row if isinstance(row, dict) else {}
    places, user, said = row.get("environments"), row.get("user"), row.get("comment")
    if row.get("state") != "approved":
        return "it is not an approval"
    if not isinstance(places, list) or "publish" not in [p.get("name") for p in places if isinstance(p, dict)]:
        return "it is not for the environment publish"
    if str(user.get("login") if isinstance(user, dict) else "").lower() != owner.lower():
        return f"it is not by {owner}"
    pattern = r"(?<![0-9a-z])" + r"\W?".join(code.split("-")) + r"(?![0-9a-z])"
    if not isinstance(said, str) or not re.search(pattern, said, re.IGNORECASE):
        return "its comment does not hold the code of this change"
    return ""


def check_approval(owner: str, code: str) -> None:
    """End the job unless GitHub's own list says that OWNER approved this run with CODE."""
    repo, run_id, token = needed("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_TOKEN")
    try:
        rows = GitHub(repo, token).call("GET", f"actions/runs/{run_id}/approvals")
    except (GitHubError, ValueError) as error:
        stop(f"Not published: who approved this run is not known: {error}.")
    if not isinstance(rows, list):
        stop("Not published: who approved this run is not known: GitHub's answer is not a list.")
    reasons = [why_not_approved(row, owner, code) for row in rows]
    set_output(approval="approved" if "" in reasons else "not_valid")
    if "" not in reasons:
        found = "; ".join(f"approval {n}: {why}" for n, why in enumerate(reasons, 1)) or "GitHub knows of none"
        stop(
            f'Not published: no valid approval ({found}). To approve, use "Re-run failed jobs" and put the code from '
            "the top of the preview in the comment."
        )


def fenced(text: str, kind: str = "") -> list[str]:
    """TEXT in a fence longer than any row of backticks in it."""
    fence = "`" * (max([2, *(len(row) for row in re.findall("`+", text))]) + 1)
    return [f"{fence}{kind}", text.rstrip("\n"), fence, ""]


ASK = "Put this code in the comment when you approve."


def take_it(run: dict[str, Any], repo: str, name: str) -> str:
    """The commands that put the change of a run that only shows it into a clone of the target. NAME is its artifact."""
    here, run_id = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_RUN_ID")
    if not here or not run_id:
        return ""
    folder = f"../factory-run-{run_id}"
    rows = [
        f"gh run download {run_id} --repo {here} --name {name} --dir {folder}",
        f"git fetch origin {run['base_sha']}",
        f"git switch --create {branch_for(int(run['issue']))} {run['base_sha']}",
        f"git apply --index {folder}/change.patch",
    ]
    where = f"In a clone of `{repo}`, with the GitHub CLI signed in. Nothing is committed or pushed:"
    return "\n".join(["# Take this change", "", where, "", *fenced("\n".join(rows), "sh")])


def summary(
    action: str, base: str, title: str, text: str, patch: str, task: str = "", code: str = "", take: str = ""
) -> str:
    """The run's summary page: the approval code, what would be published, the change, and the issue the agents read."""
    shown = patch if len(patch.encode()) <= SUMMARY_LIMIT // 2 else "Too long to show here: read it in the job's log."
    if action == "none":
        rows = ["# The change that is not published", "", *fenced(shown, "diff")] if patch else []
        return "\n".join(["# Nothing to approve", "", text, "", *rows])
    what = f"open a draft pull request to `{base}`" if action == "pr" else "write one comment on the issue"
    # First, above all text of an agent or an issue: none of it can pass for this.
    parts = [f"# Approval code: `{code}`", "", ASK, ""] if code else []
    parts += [f"# Waiting for your approval: {what}" if code else f"# Only a preview. A real run would {what}", ""]
    if action == "pr":
        parts += [f"**{title}**", ""]
    parts += [text, ""]
    if action == "pr":
        parts += ["# The whole change", "", *fenced(shown, "diff")]
        parts += [take] if take else []
    if task:
        parts += ["# The issue as the agents read it", "", *fenced(task)]
    return "\n".join(parts)


def run_job() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--ask", action="store_true")
    parser.add_argument("--expect", default="")
    args = parser.parse_args()
    seen = digest(args.run)
    if not args.dry_run and seen != args.expect:
        raise SystemExit("Not published: these are not the files the preview showed.")
    target = load_target(args.target)
    run = read(args.run / "run.json")
    review = about("review.json", args.run)
    chosen = published_change(args.run)
    result, verify = answered(args.run, chosen), about("verify.json", chosen)
    run["cost_usd"], run["cost_missing"] = total_cost(args.run)
    issue = int(run["issue"])
    # The gate runs again here, on the patch itself. The proof and the checks are the verify job's word: it ran the
    # patch's code, shut in so that this code cannot reach the answer.
    found = gate.check(chosen / "change.patch", args.repo, target) if result.get("status") == "done" else []
    action, first, detail, outcome, reasons = decide(result, verify, found, review, chosen != args.run)
    add, drop = new_labels(read(args.run / "classify.json").get("kind"), run.get("labels", []))
    note = about("release-note.json", args.run, chosen / "change.patch")
    learned = about("lessons.json", args.run)
    title = body = message = ""
    # Both a change to publish and one whose review failed are shown whole.
    shown = action == "pr" or (action == "none" and result.get("status") == "done")
    patch = (chosen / "change.patch").read_text("utf-8", "replace") if shown else ""
    if action == "pr":
        message = report.pr_title(result, issue)
        proofs = [about("proof.json", folder) for folder in (args.run, args.run / "repair")]
        title = f"{outcome}: {message}" if outcome == report.NEEDS_REVIEW else message
        body = report.pr_body(
            result, verify, run, issue, args.run_url, review, chosen != args.run, note, learned, *proofs
        )
    if args.dry_run:
        code = approval_code(seen, target, run) if args.ask and action != "none" else ""
        set_output(outcome=outcome, reasons=" ".join(reasons))  # only for the record
        set_output(
            digest=seen, action=action, lessons_digest=lessons.digest(args.run / "lessons.json") if learned else ""
        )
        print(f"DRY RUN: nothing is pushed or posted.\naction: {action}\nbase: {run['base']}")
        print(f"outcome: {outcome}{f' ({", ".join(reasons)})' if reasons else ''}")
        print(f"labels: add {add}, take off {drop}")
        if code:
            print(f"\nAPPROVAL CODE: {code}\n{ASK}\n")
        # GitHub reads "::" lines in a log as commands, and this text comes from the agent.
        pause = secrets.token_hex(16)
        print(f"::stop-commands::{pause}")
        print(
            f"title: {title}\n\n{body}"
            if action == "pr"
            else report.comment(first, detail, run, args.run_url, action == "stop")
        )
        if shown:
            print(f"\nTHE CHANGE\n{patch}")
        print(f"::{pause}::")
        if page := os.environ.get("GITHUB_STEP_SUMMARY"):
            text = body if action == "pr" else report.comment(first, detail, run, args.run_url, action == "stop")
            task = args.run / "task.md"
            issue_text = task.read_text("utf-8", "replace") if task.exists() else ""
            artifact = "coder" if chosen == args.run else "repair"
            take = take_it(run, target["repo"], artifact) if action == "pr" and not code else ""
            page_text = summary(action, run["base"], title, text, patch, issue_text, code, take)
            changes = [f"add `{name}`" for name in add] + [f"take off `{name}`" for name in drop]
            if changes and action != "none":
                page_text += f"\nLabels of the issue: {', '.join(changes)}.\n"
            Path(page).write_text(page_text, "utf-8")
        return
    if action == "none":
        return
    token, base_sha = needed("FACTORY_TOKEN", "BASE_SHA")
    if not base_sha == run.get("base_sha") == git("rev-parse", "HEAD", cwd=args.repo).strip():
        stop("Not published: the checkout, the files and intake do not name the same base commit.")
    check_approval(target["owner"], approval_code(seen, target, run))
    api = GitHub(target["repo"], token)
    if action == "pr":
        branch = branch_for(issue)
        if why := out_of_date(api, issue, run["base"], target["base_branch_pattern"]):
            stop(f"Not published: {why}.")
        push(args.repo, branch, message, api)
        owner = target["repo"].split("/")[0]
        opened = api.call("GET", f"pulls?state=open&head={owner}:{branch}")
        made = (
            opened[0]
            if opened
            else api.call(
                "POST", "pulls", {"title": title, "body": body, "head": branch, "base": run["base"], "draft": True}
            )
        )
        set_output(publication="pull_request", pull_request=str(int(made["number"])))
        needs = f" is marked {report.NEEDS_REVIEW}. {detail}"
        detail = f"#{int(made['number'])}" + (needs if detail else ", for you to check and merge.")
        if note.get("visible"):
            detail += f"\n\nWhat you will notice once it is merged and released:\n\n{report.clean(note['note'], 600)}"
    # An earlier try of this job may have got as far as the comment.
    told = f"[Run]({args.run_url})"
    comments = api.pages(f"issues/{issue}/comments")
    if not any((c.get("user") or {}).get("login") == target["app_login"] and told in c["body"] for c in comments):
        text = report.comment(first, detail, run, args.run_url, action == "stop")
        api.call("POST", f"issues/{issue}/comments", {"body": text})
    if action == "stop":
        set_output(publication="comment")
    # Last, so a label that fails does not cost the comment.
    if add:
        api.call("POST", f"issues/{issue}/labels", {"labels": add})
    for name in drop:
        try:
            api.call("DELETE", f"issues/{issue}/labels/{name}")
        except GitHubError as error:
            if error.code != 404:  # an earlier try took it off
                raise


def main() -> None:
    try:
        run_job()
    except GitHubError as error:
        stop(f'Not finished: {error}. Use "Re-run failed jobs" to try again.')
    except RuntimeError as error:  # git's, with its own words
        stop(f"Not finished: {error}")


if __name__ == "__main__":
    main()
