"""After the agent: turn its working tree into a patch and its JSON answer into result.json and cost.json.

    python -m factory.collect --repo DIR --git-dir DIR --answer FILE --out DIR

--git-dir is a copy of .git from before the agent ran, so nothing it wrote there is used.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from factory.common import set_output, show, write_json


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--git-dir", required=True, type=Path)
    parser.add_argument("--answer", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        answer = json.loads(args.answer.read_text("utf-8"))
    except (OSError, ValueError):
        answer = {}
    keys = ("subtype", "is_error", "num_turns", "total_cost_usd", "permission_denials")
    show(str({key: answer.get(key) for key in keys}))
    cost = answer.get("total_cost_usd")
    good = not answer.get("is_error", True) and answer.get("subtype") == "success"
    failed = "error" if answer.get("subtype") in (None, "success") else str(answer["subtype"])
    ended = "success" if good else failed if answer else "no_answer"  # none is left when its time was up
    write_json(args.out / "cost.json", {"cost_usd": cost, "turns": answer.get("num_turns"), "ended": ended})
    result = (answer.get("structured_output") or {}) if good else {}
    write_json(args.out / "result.json", result)
    # The checks and the reviewer only look at a change its author calls done.
    set_output(status="done" if result.get("status") == "done" else "")
    base = ["git", f"--git-dir={args.git_dir.resolve()}", f"--work-tree={args.repo.resolve()}"]
    subprocess.run([*base, "add", "--all", "."], cwd=args.repo, check=True)
    patch = subprocess.run(
        [*base, "diff", "--cached", "--binary", "--no-renames", "HEAD"], cwd=args.repo, check=True, capture_output=True
    )
    (args.out / "change.patch").write_bytes(patch.stdout)


if __name__ == "__main__":
    main()
