"""An experiment on the classifier: does it name the kind, and does it end only what should end?

    python -m factory.classify_experiment run --experiment 005      (needs ANTHROPIC_API_KEY, costs money)
    python -m factory.classify_experiment show --experiment 005 --case 21

Every issue is classified a few times, on one machine: the agent has no tool, so it cannot look at the wanted answers.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from factory import classify, experiment
from factory.common import ROOT
from factory.intake import task_text


def issue(plan: dict[str, Any], case: int) -> dict[str, Any]:
    """The case as an issue of GitHub, numbered as the case."""
    source, number = experiment.find(plan, case)["issue"]
    text = (experiment.folder(source) / "issues" / f"{number:02}.md").read_text("utf-8")
    title, _, body = text.partition("\n")
    return {"number": case, "title": title.removeprefix("# ").strip(), "body": body.strip()}


def older(plan: dict[str, Any], case: int) -> list[dict[str, Any]]:
    return classify.others([issue(plan, c["case"]) for c in plan["cases"]], case)


def task(plan: dict[str, Any], case: int) -> str:
    talk = experiment.find(plan, case).get("talk", [])
    return classify.task(task_text(issue(plan, case), talk), older(plan, case))


def ask(plan: dict[str, Any], case: int) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as folder:
        there = Path(folder)
        (there / "repo").mkdir()
        (there / "task.md").write_text(task(plan, case), "utf-8")
        env = os.environ | {"PROMPT": "classify", "BUDGET_USD": str(plan["cap_usd"])}
        command = [str(ROOT / "agent/run.sh"), plan["target"], "repo", "task.md", "answer.json"]
        subprocess.run(command, cwd=there, env=env, check=False, timeout=300, stdout=subprocess.DEVNULL)
        try:
            answer = json.loads((there / "answer.json").read_text("utf-8"))
        except (OSError, ValueError):
            answer = {}
    reply = bool(experiment.find(plan, case).get("talk"))
    return {"case": case} | classify.read(answer, older(plan, case), reply)


def ends(row: dict[str, Any]) -> bool:
    return row["kind"] in ("duplicate", "thanks")


def right(case: dict[str, Any], row: dict[str, Any]) -> bool:
    return row["kind"] in case["want"] and row["duplicate_of"] == case.get("of", 0)


def table(plan: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    cases = {c["case"]: c for c in plan["cases"]}
    lines = ["| Issues | Answers | Right | Ended | No answer |", "| --- | --- | --- | --- | --- |"]
    for name, end in (("to go on", False), ("to end", True)):
        mine = [r for r in rows if ({"duplicate", "thanks"} >= set(cases[r["case"]]["want"])) == end]
        good = sum(right(cases[r["case"]], r) for r in mine)
        lines.append(
            f"| {name} | {len(mine)} | {good} | {sum(map(ends, mine))} | {sum(r['kind'] is None for r in mine)} |"
        )
    costs = [r["cost_usd"] for r in rows]
    unknown = sum(c is None for c in costs)
    lines += ["", f"Cost: ${sum(c or 0 for c in costs):.3f}, {unknown} answers without a cost.", ""]
    lines += ["| Case | The case | Wanted | Answers | Right | A reason |", "| --- | --- | --- | --- | --- | --- |"]
    for number, case in cases.items():
        mine = [r for r in rows if r["case"] == number]
        said = [f"{r['kind']} {r['duplicate_of'] or ''}".strip() for r in mine]
        good = sum(right(case, r) for r in mine)
        # The reason of a wrong answer, when there is one.
        reason = next((r["reason"] for r in sorted(mine, key=lambda r: right(case, r))), "")
        want = " or ".join(case["want"]) + (f" {case['of']}" if "of" in case else "")
        cells = [number, case["why"], want, ", ".join(said), f"{good}/{len(mine)}", " ".join(reason.split())[:200]]
        lines.append("| " + " | ".join(str(c).replace("|", "/") for c in cells) + " |")
    return "\n".join(lines) + "\n"


def run(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Every case, some at a time. Before each group the money spent so far has to leave room for the whole group."""
    left = [c["case"] for _ in range(plan["repeats"]) for c in plan["cases"]]
    rows: list[dict[str, Any]] = []
    size, cap = plan["parallel"], plan["cap_usd"]
    with ThreadPoolExecutor(size) as pool:
        while left:
            spent = sum(cap if r["cost_usd"] is None else r["cost_usd"] for r in rows)
            if spent + size * cap > plan["stop_usd"]:
                print(f"Stopped with {len(left)} answers to go: ${spent:.2f} spent.")
                break
            rows += pool.map(lambda case: ask(plan, case), left[:size])
            left = left[size:]
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["run", "show"])
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--case", type=int)
    args = parser.parse_args()
    plan = experiment.load(args.experiment)
    if args.step == "show":
        print(task(plan, args.case))
        return
    rows = run(plan)
    text = f"# Experiment {args.experiment}\n\n{table(plan, rows)}"
    print(text + "\n" + "\n".join(json.dumps(r) for r in rows))
    if page := os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(page).write_text(text, "utf-8")


if __name__ == "__main__":
    main()
