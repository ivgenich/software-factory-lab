"""The reviewer reads old changes of the target as they were on their day. Bugs found in them later are the answer key.

    python -m factory.history_experiment matrix --experiment 009 [--round price]
    python -m factory.history_experiment prepare --experiment 009 --case 3 --repo DIR --fix DIR --out FILE
    python -m factory.history_experiment grade --experiment 009 --case 3 --clone DIR --now COMMIT \\
        --review FILE [--arm old] --out FILE
    python -m factory.history_experiment report --experiment 009 --rows DIR

--repo is a checkout of the commit before the old change, --fix one of the change itself. "grade" costs nothing and is
run by hand, in the Python of the case: --clone is a full clone of the target, --now a commit of today. It runs each of
the reviewer's tests on the old change, before and after every later fix, and today. A test that the later fix turns
from failing to passing found the same bug.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from factory import experiment, gate, prove, review
from factory.common import git, load_target, set_output, write_json


def matrix(plan: dict[str, Any], name: str = "first") -> list[dict[str, Any]]:
    """A round without a list of cases has them all. With "arms", every version of the reviewer gets each case:
    those of the round, or else those of the plan.

    A case can be of another target than the plan. Its settings are then in the experiment's own folder "targets".
    """
    wanted = plan["rounds"][name].get("cases", [case["case"] for case in plan["cases"]])
    keys = ("case", "before", "fix", "python")
    return [
        {key: case[key] for key in keys} | {"arm": arm, "target": case.get("target", plan["target"])}
        for case in plan["cases"]
        if case["case"] in wanted
        for arm in plan["rounds"][name].get("arms", plan.get("arms", ["new"]))
    ]


def prepare(name: str, case: int, repo: Path, fix: Path) -> str:
    """Stage the old change in REPO and return the reviewer's task: the commit message stands in for the issue."""
    with gate.scratch() as tmp:
        patch = experiment.fix_patch(repo, fix, Path(tmp) / "change")
        return review.prepare(repo, patch, experiment.case_task(name, case))


def outcome(source: str, clone: Path, commit: str, target: dict[str, Any]) -> str:
    """How one of the reviewer's tests does on a commit: failed, passed or unclear."""
    with gate.scratch() as tmp:
        work = Path(tmp) / "work"
        git("clone", "--quiet", "--shared", "--no-checkout", str(clone.resolve()), str(work), cwd=Path(tmp))
        git("checkout", "--quiet", commit, cwd=work)
        module = work / target["test_paths"][0].replace("*", "review_finding")
        module.write_text(source, "utf-8")
        state, _ = prove.state(prove.run(module, work, target), prove.run(module, work, target))
    return {"shown": "failed", "gone": "passed"}.get(state, "unclear")


def grade(plan: dict[str, Any], number: int, clone: Path, now: str, found: dict[str, Any]) -> dict[str, Any]:
    case = experiment.find(plan, number)
    target = load_target(case.get("target", plan["target"]))
    commits = {"before": case["before"], "change": case["fix"], "now": now}
    for later in case["later"]:
        commits |= {f"{later['commit'][:8]}^": f"{later['commit']}^", later["commit"][:8]: later["commit"]}
    rows = []
    for finding in found["findings"]:
        runs = {}
        if (finding.get("test") or "").strip():
            runs = {name: outcome(finding["test"], clone, commit, target) for name, commit in commits.items()}
        short = [later["commit"][:8] for later in case["later"]]
        same = [n for n in short if runs and (runs["change"], runs[f"{n}^"], runs[n]) == ("failed", "failed", "passed")]
        rows.append(finding | {"runs": runs, "same_as": same})
    return {"case": number} | found | {"findings": rows}


def table(plan: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    lines = [
        "| Case | Verdict | Cost | Blocking | Shown | Found by its test | With notes | Fixed today | The later bug |"
    ]
    lines += ["| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for row in sorted(rows, key=lambda r: (r["case"], r.get("arm", ""))):
        blocking = [f for f in row["findings"] if f["severity"] == "blocking"]
        shown = [f for f in blocking if f["runs"].get("change") == "failed"]
        later = experiment.find(plan, row["case"])["later"]
        same = {name for f in blocking for name in f["same_as"]}
        noted = same | {name for f in row["findings"] for name in f["same_as"]}
        cost = "unknown" if row["cost_usd"] is None else f"${row['cost_usd']:.2f}"
        fixed = sum(f["runs"]["now"] == "passed" for f in shown)
        name = f"{row['case']} {row.get('arm', '')}".strip()
        cells = [name, row["verdict"] or "none", cost, len(blocking), len(shown), f"{len(same)} of {len(later)}"]
        cells.append(f"{len(noted)} of {len(later)}")
        lines.append("| " + " | ".join(map(str, [*cells, fixed, "; ".join(k["problem"] for k in later)])) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["matrix", "prepare", "grade", "report"])
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--round", default="first")
    parser.add_argument("--case", type=int)
    parser.add_argument("--now")
    parser.add_argument("--arm", default="")
    for name in ("--repo", "--fix", "--clone", "--review", "--rows", "--out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    plan = experiment.load(args.experiment)
    if args.step == "matrix":
        if f"{experiment.READY}\n" not in (experiment.folder(args.experiment) / "prediction.md").read_text("utf-8"):
            raise SystemExit("Not started: there is no prediction.")
        wanted = plan["rounds"][args.round]
        rows = [row | {"repo": load_target(row["target"])["repo"]} for row in matrix(plan, args.round)]
        set_output(
            matrix=json.dumps(rows),
            parallel=str(wanted["parallel"]),
            cap=str(experiment.cap(plan, args.round)),
            effort=plan.get("effort", "medium"),
        )
    elif args.step == "prepare":
        args.out.write_text(prepare(args.experiment, args.case, args.repo, args.fix), "utf-8")
    elif args.step == "grade":
        row = grade(plan, args.case, args.clone, args.now, json.loads(args.review.read_text("utf-8")))
        write_json(args.out, row | ({"arm": args.arm} if args.arm else {}))
    else:
        print(table(plan, [json.loads(p.read_text("utf-8")) for p in sorted(args.rows.glob("*.json"))]))


if __name__ == "__main__":
    main()
