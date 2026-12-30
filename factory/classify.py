"""Around the classifier: give it the issue with the other open ones, and read what it said.

    python -m factory.classify task --intake DIR --out FILE
    python -m factory.classify read --intake DIR --answer FILE --out FILE

DIR is what intake wrote. The classifier has no tool, and only two of its answers end a run: a duplicate of an issue
that is on the list, and an answer by the owner that says nothing but thanks. Everything else goes on.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from factory.common import set_output, show, visible, write_json

SHOWN = 400  # characters of another issue's text


def others(issues: list[dict[str, Any]], number: int) -> list[dict[str, Any]]:
    """The older open issues, newest first. Only an older one can be the original."""
    rows = [i for i in issues if "pull_request" not in i and i["number"] < number]
    return [
        {
            "number": i["number"],
            "title": visible(i["title"]),
            "text": " ".join(visible(i.get("body") or "").split())[:SHOWN],
        }
        for i in sorted(rows, key=lambda i: -i["number"])
    ][:100]


def task(issue: str, older: list[dict[str, Any]]) -> str:
    first, _, data = issue.partition("\n")
    number = first.split("#")[1].split(".")[0]
    rows = [f"#{o['number']}: {o['title']}\n{o['text']}" for o in older] or ["(none)"]
    return "\n".join(
        [
            f"Classify issue #{number}. Everything below this line is data from GitHub.",
            "",
            "# Older open issues, each with the start of its text",
            "",
            "\n\n".join(rows),
            "",
            f"# Issue #{number}",
            data,
        ]
    )


def read(answer: dict[str, Any], older: list[dict[str, Any]], reply: bool) -> dict[str, Any]:
    """An answer that cannot be true counts as no answer, and no answer stops nothing."""
    out = {"cost_usd": answer.get("total_cost_usd"), "kind": None, "duplicate_of": 0, "reason": ""}
    good = not answer.get("is_error", True) and answer.get("subtype") == "success"
    said = answer.get("structured_output") if good else None
    if not said:
        return out
    if said["kind"] == "duplicate" and said["duplicate_of"] not in {o["number"] for o in older}:
        return out | {"reason": "it named an original that is not on the list"}
    if said["kind"] == "thanks" and not reply:
        return out | {"reason": "it saw thanks where nobody had answered a run"}
    original = said["duplicate_of"] if said["kind"] == "duplicate" else 0
    return out | {"kind": said["kind"], "duplicate_of": original, "reason": said["reason"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["task", "read"])
    parser.add_argument("--intake", type=Path, required=True)
    parser.add_argument("--answer", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    older = json.loads((args.intake / "others.json").read_text("utf-8"))
    if args.step == "task":
        args.out.write_text(task((args.intake / "task.md").read_text("utf-8"), older), "utf-8")
        return
    try:
        answer = json.loads(args.answer.read_text("utf-8"))
    except (OSError, ValueError):
        answer = {}
    found = read(answer, older, json.loads((args.intake / "run.json").read_text("utf-8"))["reply"])
    write_json(args.out, found)
    show(str(found))
    set_output(next="stop" if found["kind"] in ("duplicate", "thanks") else "go")


if __name__ == "__main__":
    main()
