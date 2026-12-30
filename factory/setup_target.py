"""Install what the target's checks need: the "setup" commands of its settings, run in its clean checkout.

python -m factory.setup_target --target NAME --repo DIR
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from factory.common import load_target, show, stop


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--repo", required=True, type=Path)
    args = parser.parse_args()
    for command in load_target(args.target)["setup"]:
        done = subprocess.run(
            command, cwd=args.repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace"
        )
        show(done.stdout, f"--- {' '.join(command)}")
        if done.returncode:
            stop(f"What the target's checks need could not be installed: {command[0]} ended with {done.returncode}.")


if __name__ == "__main__":
    main()
