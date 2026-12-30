"""What one agent may spend: its own share, and what the agents before it left of theirs.

    python -m factory.budget --own 0.65 [--before FILE=SHARE ...]

FILE is what an agent before this one left, with its "cost_usd". An agent without a known cost counts as having spent
its whole share, so all agents together never get more than the budget of the run.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def left(file: Path, share: float) -> float:
    """What is left of SHARE. Below zero when the agent went a little past it."""
    try:
        cost = json.loads(file.read_text("utf-8")).get("cost_usd")
    except (OSError, ValueError, AttributeError):
        return 0.0
    known = isinstance(cost, int | float) and not isinstance(cost, bool) and cost >= 0
    return share - cost if known else 0.0


def allowed(own: float, before: list[tuple[Path, float]]) -> float:
    """Never less than the agent's own share: what others spent too much is not taken from it."""
    return own + max(0.0, sum(left(file, share) for file, share in before))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--own", required=True, type=float)
    parser.add_argument("--before", nargs="*", default=[], metavar="FILE=SHARE")
    args = parser.parse_args()
    pairs = [row.rsplit("=", 1) for row in args.before]
    print(f"{allowed(args.own, [(Path(file), float(share)) for file, share in pairs]):.2f}")


if __name__ == "__main__":
    main()
