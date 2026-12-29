"""An experiment on the proof tests: do they notice small breaks in the change they prove? No AI runs.

    python -m factory.strength_experiment matrix --experiment 007
    python -m factory.strength_experiment run --experiment 007 --case 5 --kind wrong --repo DIR --fix DIR --out FILE
    python -m factory.strength_experiment report --experiment 007 --rows DIR

The changes are the right and wrong ones of an earlier experiment, and "own": changes the factory made itself.
--repo is a checkout of the commit before the change, --fix one of the commit with it.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from factory import experiment, gate, report, review_experiment, verify
from factory.common import load_target, set_output, write_json

KINDS = (*review_experiment.KINDS, "own")


def matrix(plan: dict[str, Any]) -> list[dict[str, Any]]:
    keys = ("case", "before", "fix", "python")
    own = [{"kind": "own"} | {key: case[key] for key in keys} for case in plan["own"]]
    return review_experiment.matrix(review_experiment.load(plan["changes_from"])) + own


def measure(plan: dict[str, Any], case: int, kind: str, repo: Path, fix: Path) -> dict[str, Any]:
    """The proof and the breaks, as in a run of the factory. The repository's checks have nothing to say here."""
    with gate.scratch() as tmp:
        made, work = Path(tmp) / "change.patch", Path(tmp) / "work"
        if kind == "wrong":
            patch = review_experiment.wrong_patch(plan["changes_from"], case)
        elif kind == "right":
            patch = review_experiment.right_patch(plan["changes_from"], case, repo, fix, made)
        else:
            patch = experiment.fix_patch(repo, fix, made)
        experiment.copy(repo, work)
        got = verify.verify(patch, work, load_target(plan["target"]) | {"checks": []})
    return {"case": case, "kind": kind, "gate": got["gate"], "proven": got["ok"], **got.get("strength", {})}


def table(rows: list[dict[str, Any]]) -> str:
    lines = ["| Case | Change | Possible | Tried | Not noticed | Seconds |", "| --- | --- | --- | --- | --- | --- |"]
    rows = sorted(rows, key=lambda r: (KINDS.index(r["kind"]), r["case"]))
    for r in rows:
        cells = [r["case"], r["kind"], *(r.get(key, "none") for key in ("possible", "tried"))]
        lines.append("| " + " | ".join(map(str, [*cells, len(r.get("unnoticed", [])), r.get("seconds", "")])) + " |")
    lines += ["", "| Case | Change | Place | Was | Became, and no test noticed |", "| --- | --- | --- | --- | --- |"]
    for r in rows:
        for row in r.get("unnoticed", []):
            words = [report.code(row[key]) for key in ("was", "now")]
            lines.append(f"| {r['case']} | {r['kind']} | {row['path']}:{row['line']} | {words[0]} | {words[1]} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["matrix", "run", "report"])
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--case", type=int)
    parser.add_argument("--kind", choices=KINDS)
    for name in ("--repo", "--fix", "--rows", "--out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    plan = experiment.load(args.experiment)
    if args.step == "matrix":
        set_output(matrix=json.dumps(matrix(plan)), target=plan["target"], repo=load_target(plan["target"])["repo"])
    elif args.step == "run":
        write_json(args.out, measure(plan, args.case, args.kind, args.repo, args.fix))
    else:
        text = table([json.loads(path.read_text("utf-8")) for path in sorted(args.rows.rglob("*.json"))])
        print(text)
        if page := os.environ.get("GITHUB_STEP_SUMMARY"):
            Path(page).write_text(text, "utf-8")


if __name__ == "__main__":
    main()
