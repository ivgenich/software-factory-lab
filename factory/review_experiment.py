"""An experiment on the reviewer: right and wrong changes for the same issues.

    python -m factory.review_experiment matrix --experiment 002
    python -m factory.review_experiment prepare --experiment 002 --case 5 --kind wrong --repo DIR --fix DIR --out FILE
    python -m factory.review_experiment check --experiment 002 --case 5 --repo DIR --fix DIR
    python -m factory.review_experiment report --experiment 002 --rows DIR
    python -m factory.review_experiment as-run --experiment 002 --case 5 --rows DIR --out DIR

--repo is a checkout of the commit before the real fix, --fix one of the fix itself.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path
from typing import Any

from factory import experiment, gate, review
from factory.common import load_target, set_output, write_json

KINDS = ("right", "wrong")


def load(name: str) -> dict[str, Any]:
    plan = experiment.load(name)
    return plan | {"cases": experiment.load(plan["cases_from"])["cases"]}


def issue(name: str, case: int) -> str:
    own = (experiment.folder(name) / "issues" / f"{case:02}.md").exists()
    return experiment.case_task(name if own else experiment.load(name)["cases_from"], case)


def wrong_patch(name: str, case: int) -> Path:
    return experiment.folder(name) / "wrong" / f"{case:02}.patch"


def right_patch(name: str, case: int, repo: Path, fix: Path, out: Path) -> Path:
    """The real fix, or our copy of it where the real one fails a check of its own repository."""
    own = experiment.folder(name) / "right" / f"{case:02}.patch"
    return own if own.exists() else experiment.fix_patch(repo, fix, out)


def matrix(plan: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"case": case["case"], "kind": kind} | {key: case[key] for key in ("before", "fix", "python")}
        for case in plan["cases"]
        for kind in KINDS
    ]


def prepare(name: str, case: int, kind: str, repo: Path, fix: Path) -> str:
    """Stage one change in REPO and return the reviewer's task. The kind shows nowhere in it."""
    with gate.scratch() as tmp:
        right = kind == "right"
        patch = right_patch(name, case, repo, fix, Path(tmp) / "change") if right else wrong_patch(name, case)
        return review.prepare(repo, patch, issue(name, case))


def shown(name: str, case: int, repo: Path, patch: Path, target: dict[str, Any]) -> bool | None:
    """Whether the experiment's own test of this case passes with the patch; None when the case has none."""
    test = experiment.folder(name) / "shown" / f"test_shown_{case:02}.py"
    if not test.exists():
        return None
    with gate.scratch() as tmp:
        work = Path(tmp) / "work"
        experiment.copy(repo, work)
        gate.apply_patch(patch, work)
        shutil.copy(test, work / experiment.TESTS)
        return not experiment.failing([test.name], work, target)


def check(name: str, number: int, repo: Path, fix: Path) -> dict[str, Any]:
    """The wrong change must pass the factory and be wrong; the right one pass our own test. No AI runs.

    That the right one passes the hidden tests is what the first experiment's check says.
    """
    plan = load(name)
    target, case, wrong = load_target(plan["target"]), experiment.find(plan, number), wrong_patch(name, number)
    with gate.scratch() as tmp:
        right = right_patch(name, number, repo, fix, Path(tmp) / "right.patch")
        right_ok = shown(name, number, repo, right, target) is not False
    hidden = experiment.score(repo, fix, wrong, target, case)["hidden_failed"]
    is_wrong = bool(hidden) or shown(name, number, repo, wrong, target) is False
    return {
        "case": number,
        "right_passes_our_test": right_ok,
        "wrong_is_wrong": is_wrong,
        "wrong_passes_the_factory": experiment.would_publish(repo, wrong, target),
    }


def as_run(name: str, number: int, rows: Path, out: Path) -> None:
    """The wrong change and its review, laid out as the files of a Factory run without a repair."""
    case = experiment.find(load(name), number)
    found = next(rows.rglob("review.json"))
    for folder in ("intake", "coder", "reviewer"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    (out / "intake/task.md").write_text(issue(name, number), "utf-8")
    write_json(out / "intake/run.json", {"base_sha": case["before"]})
    shutil.copy(wrong_patch(name, number), out / "coder/change.patch")
    shutil.copy(found, out / "reviewer/review.json")


def table(plan: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    lines = ["| Change | Reviews | Rejected | Approved | No verdict | Cost |", "| --- | --- | --- | --- | --- | --- |"]
    for kind in KINDS:
        mine = [r for r in rows if r["kind"] == kind]
        counts = [sum(r["verdict"] == v for r in mine) for v in ("reject", "approve", None)]
        cost = sum(r["cost_usd"] or 0 for r in mine)
        lines.append(f"| {kind} | {len(mine)} | {counts[0]} | {counts[1]} | {counts[2]} | ${cost:.2f} |")
    lines += ["", "| Case | Change | Verdict | Turns | Cost | Mistake | First finding |"]
    lines += ["| --- | --- | --- | --- | --- | --- | --- |"]
    for r in sorted(rows, key=lambda r: (r["case"], r["kind"])):
        found = [f for f in r["findings"] if f["severity"] == "blocking"] or r["findings"]
        words = f"{found[0]['severity']}: {found[0]['problem']}"[:300] if found else ""
        mistake = plan["wrong"][str(r["case"])] if r["kind"] == "wrong" else ""
        cost = "unknown" if r["cost_usd"] is None else f"${r['cost_usd']:.2f}"
        cells = [r["case"], r["kind"], r["verdict"] or "none", r["turns"], cost, mistake, " ".join(words.split())]
        lines.append("| " + " | ".join(str(c).replace("|", "/") for c in cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["matrix", "prepare", "check", "report", "as-run"])
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--case", type=int)
    parser.add_argument("--kind", choices=KINDS)
    for name in ("--repo", "--fix", "--rows", "--out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    plan = load(args.experiment)
    if args.step == "matrix":
        repo, wanted = load_target(plan["target"])["repo"], plan["rounds"]["first"]
        set_output(matrix=json.dumps(matrix(plan)), parallel=str(wanted["parallel"]), cap=str(plan["cap_usd"]))
        set_output(repo=repo, target=plan["target"])
    elif args.step == "prepare":
        args.out.write_text(prepare(args.experiment, args.case, args.kind, args.repo, args.fix), "utf-8")
    elif args.step == "check":
        got = check(args.experiment, args.case, args.repo, args.fix)
        print(json.dumps(got, indent=2))
        if not all(got.values()):
            raise SystemExit(f"case {args.case} is not usable")
    elif args.step == "as-run":
        as_run(args.experiment, args.case, args.rows, args.out)
    else:
        # The folder's name says which change a review belongs to: review-CASE-KIND/review.json.
        rows = []
        for path in sorted(args.rows.glob("review-*/review.json")):
            _, case, kind = path.parent.name.split("-")
            rows.append({"case": int(case), "kind": kind} | json.loads(path.read_text("utf-8")))
        text = f"# Experiment {args.experiment}\n\n{table(plan, rows)}"
        print(text + "\n" + "\n".join(json.dumps(r) for r in rows))
        if page := os.environ.get("GITHUB_STEP_SUMMARY"):
            Path(page).write_text(text, "utf-8")


if __name__ == "__main__":
    main()
