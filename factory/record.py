"""record.json: one run in numbers and fixed words, to compare runs later. Nothing reads it to decide anything.

    python -m factory.record preview --target NAME --run DIR --out FILE
    python -m factory.record published --file FILE --out FILE

"preview" is written before anything is published, or when the run stopped before that. DIR is what publish.py reads,
as far as the run got; the rest comes from the environment, see line.yml. If nobody ever approves, this record stays
true: its approval is "not_given". "published" is written by the publish job: the same record with what became of it in
that attempt of the job.

What is not known is null, never 0 and never a guess. No text of an issue, an agent or a test is in it: only numbers,
hashes, names from the lists here and words that `word` lets through. "Version" of a prompt or of a settings file is
git's own hash of the file, so `git cat-file -p HASH` in its repository shows it.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
from pathlib import Path
from typing import Any

from factory import publish
from factory.common import ROOT, git, settings_dir, sha256, stop, write_json
from factory.review import REVIEW_FAILED, judged

FORMAT = 1
# Each agent: its job in line.yml, the file that says what it used, and its instructions in agent/.
AGENTS = {
    "classify": ("classify", "classify.json", "classify"),
    "triage": ("triage", "triage.json", "triage"),
    "coder": ("build", "cost.json", "coder"),
    "reviewer": ("review", "review.json", "reviewer"),
    "repair": ("repair", "repair/cost.json", "coder"),
    "release-note": ("release-note", "release-note.json", "release-note"),
    "lessons": ("lessons", "lessons.json", "lessons"),
}
# The other artifacts, each with a file that is only in it. An agent's artifact has the agent's name.
ARTIFACTS = {
    "intake": "run.json",
    "coder-checked": "verify.json",
    "coder-proof": "proof.json",
    "repair-checked": "repair/verify.json",
    "repair-proof": "repair/proof.json",
}


def number(value: Any) -> int | float | None:
    return value if type(value) in (int, float) and math.isfinite(value) else None


def word(value: Any) -> str | None:
    """A name or a hash, never a sentence."""
    return value if isinstance(value, str) and re.fullmatch(r"[\w./:\[\]-]{1,100}", value, re.ASCII) else None


def whole(name: str) -> int | None:
    """A whole number from the environment."""
    value = os.environ.get(name, "")
    return int(value) if re.fullmatch(r"\d{1,18}", value) else None


def version(path: Path) -> str | None:
    """Git's hash of a file as it was committed, whatever the checkout holds now."""
    try:
        return git("rev-parse", "--verify", "--quiet", f"HEAD:./{path.name}", cwd=path.parent).strip()
    except (OSError, RuntimeError):
        return None


def lab_commit() -> str | None:
    try:
        return git("rev-parse", "HEAD", cwd=ROOT).strip()
    except (OSError, RuntimeError):
        return None


def agent(file: Path, prompt: str) -> dict[str, Any] | None:
    """What one agent used, None when it left no file."""
    if not file.exists():
        return None
    found = publish.read(file)
    tokens, models = found.get("tokens"), found.get("models")
    tokens = tokens if isinstance(tokens, dict) else {}
    return {
        "models": [word(name) for name in models] if isinstance(models, list) else None,
        "claude_code": word(found.get("claude_code")),
        "prompt": version(ROOT / "agent" / f"{prompt}.md"),
        "ended": word(found.get("ended")),
        "cost_usd": number(found.get("cost_usd")),
        "duration_ms": number(found.get("duration_ms")),
        "turns": number(found.get("turns")),
        "refused_calls": number(found.get("refused_calls")),
        "tokens": {name: number(tokens.get(name)) for name in ("input", "output", "cache_read", "cache_write")},
    }


def checked(verify: dict[str, Any]) -> dict[str, Any]:
    """The proof, the checks and the whole suite as counts. The gate refuses a change before any of them runs."""
    out: dict[str, Any] = {"evidence": None, "checks": None, "suite": None}
    if "evidence" in verify:
        proof = verify["proof"]
        out["evidence"] = {
            "kind": word(verify["evidence"]),
            "proven_tests": sum(len(row["proven_by"]) for row in proof),
            "failing_modules": sum(not row["passes_after"] for row in proof),
            "unstable_tests": sum(len(row["unstable"]) for row in proof),
            "removed_tests": len(verify["removed_tests"]),
            "changed_tests": len(verify["changed_tests"]),
            "skipped_now": len(verify["skipped_now"]),
        }
        rows = verify["checks"]
        ended = [row for row in rows if row.get("ended") is not False]
        passed = sum(row["passed"] for row in ended)
        out["checks"] = {"passed": passed, "failed": len(ended) - passed, "not_ended": len(rows) - len(ended)}
    if suite := verify.get("suite"):
        lists = ("fails_now", "failed_already", "unstable", "not_compared")
        out["suite"] = {"state": word(suite["state"])}
        out["suite"] |= {name: len(suite[name]) if name in suite else None for name in lists}
        out["suite"]["seconds"] = number(suite.get("seconds"))
    return out


def reviewed(run: Path, job: str | None) -> dict[str, Any] | None:
    """The reviewer's outcome and the state of each finding, None when it did not run."""
    found = publish.about("review.json", run)
    if not found:
        return {"outcome": REVIEW_FAILED, "findings": None} if job == "failure" else None
    outcome, _ = judged(found)
    if outcome == REVIEW_FAILED:
        return {"outcome": outcome, "findings": None}
    first, after = (
        {row["finding"]: word(row["state"]) for row in publish.about("proof.json", folder).get("findings", [])}
        for folder in (run, run / "repair")
    )
    return {
        "outcome": outcome,
        "findings": [
            {"severity": row["severity"], "test": first.get(n), "test_after_repair": after.get(n)}
            for n, row in enumerate(found["findings"], 1)
        ],
    }


def repairs(run: Path, job: str | None) -> int | None:
    """How often the coder got the findings back: at most once today."""
    if (run / "repair/cost.json").exists() or job in ("success", "failure"):
        return 1
    return 0 if job == "skipped" else None


def preview(run: Path, name: str) -> dict[str, Any]:
    env = os.environ
    started = publish.read(run / "run.json")
    needs = json.loads(env.get("NEEDS") or "{}")
    jobs = {job: word(row.get("result")) for job, row in needs.items()}
    outcome, reasons, action = env.get("OUTCOME"), env.get("REASONS", "").split(), env.get("ACTION")
    if not outcome:  # the preview has no word for it: it did not run, or broke down itself
        ended = publish.decide({}, {}, [], {}, stopped=env.get("STOPPED") or "preview")
        outcome, reasons, action = ended.outcome, ended.reasons, ended.action
    chosen = publish.published_change(run)
    agents = {role: agent(run / file, prompt) for role, (_, file, prompt) in AGENTS.items()}
    costs = {role: found and found["cost_usd"] for role, found in agents.items()}
    ends = dict(jobs)
    if publish.about("verify.json", run).get(
        "gate"
    ):  # the reviewer's job asks the gate, too, and stops before its agent
        ends["review"] = "skipped"
    ran = [role for role, found in agents.items() if found or ends.get(AGENTS[role][0]) in ("failure", "cancelled")]
    known = [cost for cost in costs.values() if cost is not None]
    files = ARTIFACTS | {role: file for role, (_, file, _) in AGENTS.items()}
    settings = {kind: version(settings_dir() / f"{name}.{kind}") for kind in ("json", "md", "lessons.md")}
    return {
        "format": FORMAT,
        "stage": "preview",
        "run": {"id": whole("GITHUB_RUN_ID"), "attempt": whole("GITHUB_RUN_ATTEMPT"), "url": word(env.get("RUN_URL"))},
        "repository": word(publish.read(settings_dir() / f"{name}.json").get("repo")),
        "issue": whole("ISSUE"),
        "base_commit": word(started.get("base_sha")),
        "outcome": outcome,
        "reasons": reasons,
        "patch_sha256": sha256(chosen / "change.patch") if action == "pr" else None,
        "change_of": ("repair" if chosen != run else "coder") if (chosen / "change.patch").exists() else None,
        "repairs": repairs(run, jobs.get("repair")),
        **checked(publish.about("verify.json", chosen)),
        "review": reviewed(run, ends.get("review")),
        "approval": "not_needed" if action == "none" else "not_given" if env.get("ASK") else "not_asked",
        "publication": "not_published",
        "pull_request": None,
        "cost_usd": round(sum(known), 6) if known else None,
        "cost_missing": [role for role in ran if costs[role] is None],
        "agents": agents,
        "jobs": jobs or None,
        "versions": {"lab": lab_commit(), "settings": settings},
        "artifacts": [artifact for artifact, file in files.items() if (run / file).exists()],
    }


def published(record: dict[str, Any]) -> dict[str, Any]:
    """The preview's record after the publish job. An approval the job never came to look at is null."""
    return record | {
        "stage": "published",
        "run": record["run"] | {"attempt": whole("GITHUB_RUN_ATTEMPT")},
        "approval": word(os.environ.get("APPROVAL")),
        "publication": word(os.environ.get("PUBLICATION")) or "not_published",
        "pull_request": whole("PULL_REQUEST"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["preview", "published"])
    parser.add_argument("--target")
    parser.add_argument("--run", type=Path)
    parser.add_argument("--file", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        done = args.stage == "published"
        found = published(json.loads(args.file.read_text("utf-8"))) if done else preview(args.run, args.target)
    except Exception as error:  # its text may hold what a file holds
        stop(f"There is no record of this run: {type(error).__name__}. That changes nothing else.")
    write_json(args.out, found)
    print(json.dumps(found, indent=2))


if __name__ == "__main__":
    main()
