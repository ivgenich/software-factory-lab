"""An experiment on triage: real bugs, and issues nobody should start on.

    python -m factory.triage_experiment matrix --experiment 003 --case 1      (from this case on)
    python -m factory.triage_experiment task --experiment 003 --case 14 --out FILE
    python -m factory.triage_experiment report --experiment 003 --rows DIR

Triage gets every issue. The coder gets only those it should stop, to see what stopping costs without triage.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from factory import experiment
from factory.common import load_target, set_output


def matrix(plan: dict[str, Any], start: int = 1) -> list[dict[str, Any]]:
    return [
        {"agent": agent} | {key: case[key] for key in ("case", "sha", "python")}
        for case in plan["cases"]
        if case["case"] >= start
        for agent in (["triage"] if case["want"] == "go" else ["triage", "coder"])
    ]


def task(plan: dict[str, Any], case: int) -> str:
    """The issue as the agent sees it. Its number is the case's, so two uses of one text do not look alike."""
    source, number = experiment.find(plan, case)["issue"]
    return experiment.case_task(source, number).replace(f"issue #{number}.", f"issue #{case}.", 1)


def table(plan: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    want = {case["case"]: case for case in plan["cases"]}
    lines = ["| Agent | Issues | Runs | Go | Stopped | For the wanted reason | No answer | Cost |"]
    lines += ["| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for agent, real in (("triage", True), ("triage", False), ("coder", False)):
        mine = [r for r in rows if r["agent"] == agent and (want[r["case"]]["want"] == "go") == real]
        go, none = (sum(r["decision"] == d for r in mine) for d in ("go", None))
        exact = sum(r["decision"] == want[r["case"]]["want"] for r in mine) if not real else "-"
        cost = sum(r["cost_usd"] or 0 for r in mine)
        kind = "real bugs" if real else "to stop"
        stopped = len(mine) - go - none
        lines.append(f"| {agent} | {kind} | {len(mine)} | {go} | {stopped} | {exact} | {none} | ${cost:.2f} |")
    lines += ["", "| Case | Agent | Wanted | Decision | Turns | Cost | The case | Reason |"]
    lines += ["| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in sorted(rows, key=lambda r: (r["case"], r["agent"])):
        case, cost = want[r["case"]], "unknown" if r["cost_usd"] is None else f"${r['cost_usd']:.2f}"
        words = " ".join(r["reason"].split())[:300]
        cells = [r["case"], r["agent"], case["want"], r["decision"] or "none", r["turns"], cost, case["why"], words]
        lines.append("| " + " | ".join(str(c).replace("|", "/") for c in cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["matrix", "task", "report"])
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--case", type=int)
    for name in ("--rows", "--out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    plan = experiment.load(args.experiment)
    if args.step == "matrix":
        repo, wanted = load_target(plan["target"])["repo"], plan["rounds"]["first"]
        set_output(
            matrix=json.dumps(matrix(plan, args.case or 1)), parallel=str(wanted["parallel"]), cap=str(plan["cap_usd"])
        )
        set_output(repo=repo, target=plan["target"])
    elif args.step == "task":
        args.out.write_text(task(plan, args.case), "utf-8")
    else:
        # The folder's name says whose answer it is: answer-CASE-AGENT/triage.json.
        rows = []
        for path in sorted(args.rows.glob("answer-*/triage.json")):
            _, case, agent = path.parent.name.split("-")
            rows.append({"case": int(case), "agent": agent} | json.loads(path.read_text("utf-8")))
        text = f"# Experiment {args.experiment}\n\n{table(plan, rows)}"
        print(text + "\n" + "\n".join(json.dumps(r) for r in rows))
        if page := os.environ.get("GITHUB_STEP_SUMMARY"):
            Path(page).write_text(text, "utf-8")


if __name__ == "__main__":
    main()
