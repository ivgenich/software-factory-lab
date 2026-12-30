"""An experiment on the whole way of a change: the coder, the checks, the reviewer, its tests, and the repair.

    python -m factory.path_experiment matrix --experiment 010
    python -m factory.path_experiment check --experiment 010 --case 5 --repo DIR --fix DIR
    python -m factory.path_experiment grade --experiment 010 --case 5 --repo DIR --fix DIR --patch FILE --out FILE
    python -m factory.path_experiment row --experiment 010 --case 5 --run DIR --out FILE
    python -m factory.path_experiment report --experiment 010 --rows DIR

--repo is a checkout of the commit before the real fix, --fix one of the fix itself. The issues are vague, so the real
fix's own tests cannot judge: they want names and texts nobody could guess. hidden/NN.py checks only what the person
who wrote the issue would see. The other modules are the repository's own from before the fix, without the ones that
the fix changed. No agent sees either.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path
from typing import Any

from factory import experiment, gate, verify
from factory.common import load_target, set_output, write_json
from factory.publish import read

HIDDEN = "test_hidden_case.py"
FIRST, REPAIRED = "coder", "repair"


def matrix(plan: dict[str, Any]) -> list[dict[str, Any]]:
    return [{key: case[key] for key in ("case", "before", "fix", "python")} for case in plan["cases"]]


def score(
    name: str, case: dict[str, Any], repo: Path, fix: Path, patch: Path | None, target: dict[str, Any]
) -> dict[str, Any]:
    """Whether the hidden test passes, and then every other module of the repository."""
    with gate.scratch() as tmp:
        work = Path(tmp) / "work"
        try:
            experiment.with_hidden_tests(repo, repo, patch, work)
        except RuntimeError as error:
            return {"hidden_failed": [f"the patch does not apply: {error}"], "others_failed": [], "correct": False}
        folder = work / experiment.TESTS
        shutil.copy(experiment.folder(name) / "hidden" / f"{case['case']:02}.py", folder / HIDDEN)
        hidden = experiment.failing([HIDDEN], work, target)
        left_out = {HIDDEN, *case["left_out"], *experiment.hidden_modules(repo, fix)}
        rest = sorted(p.name for p in folder.glob("test_*.py") if p.name not in left_out)
        others = [] if hidden else experiment.failing(rest, work, target, may_be_empty=True)
    return {"hidden_failed": hidden, "others_failed": others, "correct": not hidden and not others}


def checked(repo: Path, patch: Path, target: dict[str, Any]) -> dict[str, Any]:
    """What the job `verify` says. Checks that already fail on the old commit are left out."""
    with gate.scratch() as tmp:
        clean, work = Path(tmp) / "clean", Path(tmp) / "work"
        experiment.copy(repo, clean)
        experiment.copy(repo, work)
        checks = [c for c in target["checks"] if verify.run(c, clean)[0]]
        report = verify.verify(patch, work, target | {"checks": checks})
    why = [*report["gate"], *(f"{c['command']} fails" for c in report["checks"] if not c["passed"])]
    why += [f"{p['module']} fails" for p in report["proof"] if not p["passes_after"]]
    if not report["gate"] and report.get("evidence") == "none":
        why.append("no test shows the change")
    return {"ok": report["ok"], "why": why, "files": len(patch_files(repo, patch))}


def patch_files(repo: Path, patch: Path) -> list[str]:
    with gate.scratch() as tmp:
        work = Path(tmp) / "work"
        experiment.copy(repo, work)
        gate.apply_patch(patch, work)
        return [row["path"] for row in gate.changed_files(work)]


def grade(name: str, number: int, repo: Path, fix: Path, patch: Path) -> dict[str, Any]:
    plan = experiment.load(name)
    target, case = load_target(plan["target"]), experiment.find(plan, number)
    empty = {"ok": False, "why": ["there is no change"], "files": 0, "correct": False}
    if not patch.exists() or not patch.stat().st_size:
        return empty | {"hidden_failed": [], "others_failed": []}
    found = score(name, case, repo, fix, patch, target)
    try:
        return found | checked(repo, patch, target)
    except RuntimeError as error:
        return found | empty | {"why": [str(error)]}


def row(case: int, run: Path) -> dict[str, Any]:
    """One case, from what each job left in RUN: coder/, coder-grade/, review/, repair/ and repair-grade/."""
    first, second = read(run / "coder-grade/grade.json"), read(run / "repair-grade/grade.json")
    review, result = read(run / "review/review.json"), read(run / "coder/result.json")
    fixed = read(run / "repair/result.json")
    costs = {
        "coder": read(run / "coder/cost.json").get("cost_usd"),
        "reviewer": review.get("cost_usd"),
        "repair": read(run / "repair/cost.json").get("cost_usd"),
    }
    ready = result.get("status") == "done" and first.get("ok") is True
    repaired = fixed.get("status") == "done" and second.get("ok") is True
    if not ready or review.get("verdict") is None:
        opened = ""
    else:
        opened = REPAIRED if review["verdict"] == "reject" and repaired else FIRST
    correct = {FIRST: first.get("correct"), REPAIRED: second.get("correct")}
    return {
        "case": case,
        "status": result.get("status"),
        "ended": read(run / "coder/cost.json").get("ended"),
        "coder": first,
        "verdict": review.get("verdict"),
        "findings": review.get("findings", []),
        "proof": read(run / "review/proof.json").get("findings", []),
        "repair_status": fixed.get("status"),
        "repair": second,
        "opened": opened,
        "outcome": ("right" if correct[opened] else "wrong") if opened else "none",
        "questions": result.get("questions", []),
        "assumptions": result.get("assumptions", []),
        "costs": costs,
    }


def table(rows: list[dict[str, Any]]) -> str:
    rows = sorted(rows, key=lambda r: r["case"])
    count = {name: sum(r["outcome"] == name for r in rows) for name in ("right", "wrong", "none")}
    alone = sum(r["coder"].get("correct") is True for r in rows)
    total = sum(cost or 0 for r in rows for cost in r["costs"].values())
    lines = [
        "| Cases | Right change opened | Wrong change opened | Nothing opened | Right before the review | Cost |",
        "| --- | --- | --- | --- | --- | --- |",
        f"| {len(rows)} | {count['right']} | {count['wrong']} | {count['none']} | {alone} | ${total:.2f} |",
        "",
        "| Case | Coder | Right | Checks | Verdict | Repair right | Opened | Outcome | Cost | What failed |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        first, second = r["coder"], r["repair"]
        failed = [*first.get("hidden_failed", []), *first.get("others_failed", []), *first.get("why", [])]
        failed += [f"repair: {n}" for key in ("hidden_failed", "others_failed", "why") for n in second.get(key, [])]
        cells = [r["case"], r["status"] or r["ended"] or "did not run", "yes" if first.get("correct") else "no"]
        cells += ["pass" if first.get("ok") else "fail", r["verdict"] or "-"]
        cells += [("yes" if second["correct"] else "no") if second else "-", r["opened"] or "-", r["outcome"]]
        cells += [f"${sum(c or 0 for c in r['costs'].values()):.2f}", ", ".join(failed).replace("|", "/")[:250]]
        lines.append("| " + " | ".join(map(str, cells)) + " |")
    return "\n".join(lines) + "\n"


def check(name: str, number: int, repo: Path, fix: Path) -> None:
    """A case is usable when its hidden test fails before the real fix and everything passes after it. No AI runs."""
    plan = experiment.load(name)
    target, case = load_target(plan["target"]), experiment.find(plan, number)
    before = score(name, case, repo, fix, None, target)
    with gate.scratch() as tmp:
        after = score(name, case, repo, fix, experiment.fix_patch(repo, fix, Path(tmp) / "fix.patch"), target)
    print(json.dumps({"case": number, "before": before, "after": after}, indent=2))
    if before["hidden_failed"] != [HIDDEN] or not after["correct"]:
        raise SystemExit(f"case {number} is not usable")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["matrix", "check", "grade", "row", "report"])
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--case", type=int)
    for name in ("--repo", "--fix", "--patch", "--run", "--rows", "--out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.step == "matrix":
        plan = experiment.load(args.experiment)
        if f"{experiment.READY}\n" not in (experiment.folder(args.experiment) / "prediction.md").read_text("utf-8"):
            raise SystemExit("Not started: there is no prediction.")
        wanted = plan["rounds"]["first"]
        set_output(matrix=json.dumps(matrix(plan)), parallel=str(wanted["parallel"]), target=plan["target"])
        set_output(repo=load_target(plan["target"])["repo"], **{k: str(v) for k, v in plan["shares"].items()})
    elif args.step == "check":
        check(args.experiment, args.case, args.repo, args.fix)
    elif args.step == "grade":
        found = grade(args.experiment, args.case, args.repo, args.fix, args.patch)
        write_json(args.out, found)
        print(json.dumps(found, indent=2))
        set_output(ok=str(found["ok"]).lower())
    elif args.step == "row":
        write_json(args.out, row(args.case, args.run))
    else:
        rows = [json.loads(p.read_text("utf-8")) for p in sorted(args.rows.rglob("*.json"))]
        text = f"# Experiment {args.experiment}\n\n{table(rows)}"
        print(text + "\n" + "\n".join(json.dumps(r) for r in rows))
        if page := os.environ.get("GITHUB_STEP_SUMMARY"):
            Path(page).write_text(text, "utf-8")


if __name__ == "__main__":
    main()
