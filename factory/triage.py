"""Around triage: read what it decided, in the coder's words or its own.

python -m factory.triage --answer FILE --out FILE
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from factory.common import set_output, write_json


def read(answer: dict[str, Any]) -> dict[str, Any]:
    """No answer is no decision. The coder's "done" is a "go", so the two can be compared."""
    out = {"cost_usd": answer.get("total_cost_usd"), "turns": answer.get("num_turns")}
    good = not answer.get("is_error", True) and answer.get("subtype") == "success"
    said = answer.get("structured_output") if good else None
    if not said:
        return out | {"decision": None, "reason": "", "place": "", "question": ""}
    decision = said.get("decision") or {"done": "go"}.get(said["status"], said["status"])
    reason = said.get("reason") or said.get("summary", "")
    return out | {"decision": decision, "reason": reason, "place": said.get("place", ""), "question": said["question"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--answer", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        answer = json.loads(args.answer.read_text("utf-8"))
    except (OSError, ValueError):
        answer = {}
    found = read(answer)
    write_json(args.out, found)
    cost = found["cost_usd"]
    set_output(decision=found["decision"] or "", cost="unknown" if cost is None else f"{cost:.4f}")


if __name__ == "__main__":
    main()
