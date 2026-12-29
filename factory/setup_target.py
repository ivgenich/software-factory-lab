"""Install what the target's checks need: the "setup" commands of its settings, run in its clean checkout.

python -m factory.setup_target --target NAME --repo DIR
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from factory.common import load_target


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--repo", required=True, type=Path)
    args = parser.parse_args()
    for command in load_target(args.target)["setup"]:
        subprocess.run(command, cwd=args.repo, check=True)


if __name__ == "__main__":
    main()
