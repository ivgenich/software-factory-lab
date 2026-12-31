"""Do lessons from earlier bugs help to find later ones? The target's history, played again in order of time.

    python -m factory.lessons_experiment write --experiment 014 --clone DIR --out lessons.json
    python -m factory.lessons_experiment give --experiment 014 --case 3

"write" pays for one lessons agent for each later repair in cases.json, in order of time. The repair's commit message
stands in for the owner's words, and each agent gets the lessons before it. All of them are taken, nobody picks.
"give" puts the lessons in targets/ that a change could have had: from bugs that were repaired before it was made.
--clone is a full clone of the target.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from factory import experiment, gate, lessons, notes, publish
from factory.common import ROOT, git, show, visible, write_json


def events(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """The later repairs that are older than some change, in order of time."""
    last = max(case["at"] for case in plan["cases"])
    rows = [{"case": case["case"]} | later for case in plan["cases"] for later in case["later"] if later["at"] < last]
    return sorted(rows, key=lambda row: (row["at"], row["case"]))


def known(rows: list[dict[str, Any]], at: int) -> str:
    """The lessons file from what was repaired before AT. The very change that repaired a bug does not count."""
    found = [lesson for row in rows if row["at"] < at for lesson in row["lessons"]]
    return lessons.with_lessons("", found) if found else ""


def put(target: str, text: str) -> None:
    file = ROOT / "targets" / f"{target}.lessons.md"
    file.unlink(missing_ok=True)
    if text:
        file.write_text(text, "utf-8")


def checkout(clone: Path, commit: str, to: Path) -> None:
    """The files of a commit in a new repository without a history."""
    to.mkdir()
    data = subprocess.run(["git", "archive", commit], cwd=clone, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(to)], input=data, check=True)
    git("init", "--quiet", cwd=to)
    git("add", "--all", "--force", ".", cwd=to)
    git("-c", "user.name=x", "-c", "user.email=x@x", "commit", "--quiet", "--no-verify", "-m", "x", cwd=to)


def prepare(name: str, event: dict[str, Any], case: dict[str, Any], clone: Path, tmp: Path) -> str:
    """Put the old change into tmp/repo and return the agent's task."""
    checkout(clone, case["before"], tmp / "repo")
    run = tmp / "run"
    run.mkdir()
    diff = git("diff", "--binary", "--no-renames", case["before"], case["fix"], cwd=clone)
    (run / "change.patch").write_text(diff, "utf-8")
    words = visible(git("log", "-1", "--format=%B", event["commit"], cwd=clone))
    write_json(run / "owner.json", {"kind": "late", "words": [words], "bugs": []})
    return notes.owner_task(run, tmp / "repo", experiment.case_task(name, case["case"]))


def ask(target: str, tmp: Path, most: float) -> dict[str, Any]:
    env = os.environ | {"PROMPT": "lessons", "EFFORT": "low", "BUDGET_USD": str(most)}
    command = [str(ROOT / "agent/run.sh"), target, str(tmp / "repo"), str(tmp / "task.md"), str(tmp / "answer.json")]
    subprocess.run(command, env=env, timeout=900, check=False)
    return notes.read_lessons(publish.read(tmp / "answer.json"))


def write(name: str, clone: Path, out: Path) -> None:
    plan = experiment.load(name)
    limit, target = plan["rounds"]["lessons"], plan["target"]
    rows: list[dict[str, Any]] = []
    spent = 0.0
    for event in events(plan):
        if spent + limit["cap_usd"] > limit["stop_usd"]:
            print("Stopped: the round's stop is near.")
            break
        put(target, known(rows, event["at"]))
        with gate.scratch() as folder:
            tmp = Path(folder)
            task = prepare(name, event, experiment.find(plan, event["case"]), clone, tmp)
            (tmp / "task.md").write_text(task, "utf-8")
            found = ask(target, tmp, limit["cap_usd"])
        spent += limit["cap_usd"] if found["cost_usd"] is None else found["cost_usd"]
        keep = ("cost_usd", "ended", "summary", "lessons")
        rows.append({key: event[key] for key in ("case", "commit", "at")} | {key: found[key] for key in keep})
        write_json(out, rows)
        print(f"case {event['case']}: {len(found['lessons'])} lessons, ${spent:.2f} so far", flush=True)
    show(out.read_text("utf-8"), "THE LESSONS")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["write", "give"])
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--case", type=int)
    parser.add_argument("--clone", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.step == "write":
        write(args.experiment, args.clone, args.out)
        return
    plan = experiment.load(args.experiment)
    rows = json.loads((experiment.folder(args.experiment) / "lessons.json").read_text("utf-8"))
    text = known(rows, experiment.find(plan, args.case)["at"])
    if not text:
        raise SystemExit("No lessons for this case: a review of it would measure nothing.")
    put(plan["target"], text)
    print(f"{text.count(chr(10) + '- ')} lessons")


if __name__ == "__main__":
    main()
