"""An experiment on the reviewer's tests and on the repair round, with the right and wrong changes of an earlier one.

    python -m factory.proof_experiment matrix --experiment 008 [--round first]
    python -m factory.proof_experiment patch --experiment 008 --case 5 --kind wrong --repo DIR --fix DIR --out FILE
    python -m factory.proof_experiment task --experiment 008 --case 5 --repo DIR --patch FILE --review FILE \\
        --proof FILE --out FILE
    python -m factory.proof_experiment grade --experiment 008 --case 5 --kind wrong --repo DIR --fix DIR --run DIR \\
        --out FILE
    python -m factory.proof_experiment report --experiment 008 --rows DIR

--repo is a checkout of the commit before the real fix, --fix one of the fix itself. --run holds review.json and
proof.json of the change, and when there was a repair its files in repair/. Only the agents cost money.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path
from typing import Any

from factory import experiment, gate, prove, review, review_experiment
from factory.common import load_target, set_output, write_json
from factory.publish import read


def matrix(plan: dict[str, Any], name: str = "first") -> list[dict[str, Any]]:
    """The wrong changes first: when the round's stop is reached, the missing ones are right changes. A round with
    from_run takes the reviews of that run and only repairs the changes it names."""
    rows, wanted = review_experiment.matrix(review_experiment.load(plan["changes_from"])), plan["rounds"][name]
    if "cases" in wanted:
        rows = [row for row in rows if row["kind"] == wanted["kind"] and row["case"] in wanted["cases"]]
    return sorted(rows, key=lambda row: (row["kind"] != "wrong", row["case"]))


def patch(plan: dict[str, Any], case: int, kind: str, repo: Path, fix: Path, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    if kind == "wrong":
        shutil.copy(review_experiment.wrong_patch(plan["changes_from"], case), out)
    elif (found := review_experiment.right_patch(plan["changes_from"], case, repo, fix, out)) != out:
        shutil.copy(found, out)


def grade(plan: dict[str, Any], case: int, kind: str, repo: Path, fix: Path, run: Path) -> dict[str, Any]:
    """The review, what its tests show, and whether the repaired change is right: the real fix's tests decide that."""
    said, proof = read(run / "review.json"), read(run / "proof.json").get("findings", [])
    row = {"case": case, "kind": kind, "verdict": said.get("verdict"), "review_usd": said.get("cost_usd")}
    row |= {"findings": said.get("findings", []), "proof": proof, "repair": None}
    change = run / "repair/change.patch"
    if not (run / "repair/cost.json").exists():
        return row
    result = read(run / "repair/result.json")
    fixed = {"status": result.get("status"), "assumptions": result.get("assumptions", [])}
    fixed |= {"cost_usd": read(run / "repair/cost.json").get("cost_usd"), "correct": False, "gate_ok": False}
    row["repair"] = fixed
    if not change.exists() or not change.stat().st_size:
        return row
    name, target = plan["changes_from"], load_target(plan["target"])
    facts = experiment.find(review_experiment.load(name), case)
    fixed |= experiment.score(repo, fix, change, target, facts)
    fixed["own_test"] = review_experiment.shown(name, case, repo, change, target)
    fixed["correct"] = fixed["correct"] and fixed["own_test"] is not False
    fixed["gate_ok"] = experiment.would_publish(repo, change, target)
    with gate.scratch() as tmp:
        work = Path(tmp) / "work"
        experiment.copy(repo, work)
        fixed["proof"] = prove.prove(change, said, work, target)
    return row


def states(rows: list[dict[str, Any]]) -> str:
    return ", ".join(r["state"] for r in rows if r["severity"] == "blocking") or "-"


def table(rows: list[dict[str, Any]]) -> str:
    rows = sorted(rows, key=lambda r: (r["kind"] != "wrong", r["case"]))
    lines = ["| Change | Reviewed | Rejected | With a problem shown | Repaired | Right after it | Cost |"]
    lines += ["| --- | --- | --- | --- | --- | --- | --- |"]
    for kind in ("wrong", "right"):
        mine = [r for r in rows if r["kind"] == kind and r["verdict"]]
        rejected = [r for r in mine if r["verdict"] == "reject"]
        seen = sum(any(p["state"] == "shown" for p in r["proof"] if p["severity"] == "blocking") for r in rejected)
        fixed = [r["repair"] for r in rejected if r["repair"]]
        cost = sum(r["review_usd"] or 0 for r in mine) + sum(f["cost_usd"] or 0 for f in fixed)
        cells = [kind, len(mine), len(rejected), seen, len(fixed), sum(f["correct"] for f in fixed), f"${cost:.2f}"]
        lines.append("| " + " | ".join(map(str, cells)) + " |")
    lines += ["", "| Case | Change | Verdict | Tests | After the repair | Right | Passes the factory | First finding |"]
    lines += ["| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        fixed = r["repair"] or {}
        first = next((f["problem"] for f in r["findings"] if f["severity"] == "blocking"), "")
        after = states(fixed.get("proof", [])) if fixed else "-"
        words = [("yes" if fixed[key] else "no") if fixed else "-" for key in ("correct", "gate_ok")]
        cells = [r["case"], r["kind"], r["verdict"] or "none", states(r["proof"]), after, *words]
        lines.append("| " + " | ".join([*map(str, cells), " ".join(first.split()).replace("|", "/")[:250]]) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["matrix", "patch", "task", "grade", "report"])
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--round", default="first")
    parser.add_argument("--case", type=int)
    parser.add_argument("--kind", choices=review_experiment.KINDS)
    for name in ("--repo", "--fix", "--patch", "--review", "--proof", "--run", "--rows", "--out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    plan = experiment.load(args.experiment)
    if args.step == "matrix":
        repo, wanted = load_target(plan["target"])["repo"], plan["rounds"][args.round]
        if f"{experiment.READY}\n" not in (experiment.folder(args.experiment) / "prediction.md").read_text("utf-8"):
            raise SystemExit("Not started: there is no prediction.")
        set_output(
            matrix=json.dumps(matrix(plan, args.round)), parallel=str(wanted["parallel"]), cap=str(plan["cap_usd"])
        )
        set_output(repo=repo, target=plan["target"], from_run=str(wanted.get("from_run", "")))
    elif args.step == "patch":
        patch(plan, args.case, args.kind, args.repo, args.fix, args.out)
    elif args.step == "task":
        issue = review_experiment.issue(plan["changes_from"], args.case)
        args.out.write_text(review.repair(args.repo, args.patch, issue, read(args.review), read(args.proof)), "utf-8")
    elif args.step == "grade":
        row = grade(plan, args.case, args.kind, args.repo, args.fix, args.run)
        write_json(args.out, row)
        print(json.dumps(row, indent=2, ensure_ascii=False))
    else:
        rows = [json.loads(p.read_text("utf-8")) for p in sorted(args.rows.rglob("*.json"))]
        text = f"# Experiment {args.experiment}\n\n{table(rows)}"
        print(text + "\n" + "\n".join(json.dumps(r) for r in rows))
        if page := os.environ.get("GITHUB_STEP_SUMMARY"):
            Path(page).write_text(text, "utf-8")


if __name__ == "__main__":
    main()
