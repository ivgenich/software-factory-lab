"""Install what the target's checks need: the "setup" commands of its settings, run in its clean checkout.

    python -m factory.setup_target --target NAME --repo DIR [--python FILE]

With --python, for a job that gets a secret later, the commands are shut in: they can write to the checkout and to the
folder of that Python, not to .git, to the factory or to the files that change GitHub's later steps. Nothing they start
goes on after them, and sudo does not work. They do have the network. What they installed is still code of others: only
the agent's sandbox may run it, never a step with the secret.
"""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

from factory.common import git, load_target, show, stop

STEP_FILES = {"GITHUB_ENV", "GITHUB_PATH", "GITHUB_OUTPUT", "GITHUB_STATE", "GITHUB_STEP_SUMMARY"}
ELSEWHERE = set("--prefix -C --dir --cwd --filter -F -r -w --workspace --workspaces workspace --recursive".split())
NEEDS = (  # words of a command, and the files one of which it cannot work without
    ({"npm", "ci"}, ("package-lock.json", "npm-shrinkwrap.json")),
    ({"pnpm", "--frozen-lockfile"}, ("pnpm-lock.yaml",)),
    ({"yarn", "--frozen-lockfile"}, ("yarn.lock",)),
    ({"yarn", "--immutable"}, ("yarn.lock",)),
    ({"npm", "run"}, ("package.json",)),
    ({"npm", "test"}, ("package.json",)),
)


def shut_in(command: list[str], repo: Path, python: Path) -> list[str]:
    """COMMAND in bubblewrap, with PYTHON's programs first on its PATH and an empty home folder."""
    repo, folder = repo.resolve(), python.parent.parent.resolve()
    shut = ["bwrap", "--unshare-all", "--share-net", "--die-with-parent", "--new-session", "--ro-bind", "/", "/"]
    shut += ["--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", "/run"]
    shut += ["--ro-bind-try", "/run/systemd/resolve", "/run/systemd/resolve"]  # /etc/resolv.conf links to it
    shut += ["--bind", str(folder), str(folder), "--bind", str(repo), str(repo)]
    for name in (".git", ".factory"):  # .factory: the settings and notes of a target that keeps its own
        shut += ["--ro-bind-try", str(repo / name), str(repo / name)]
    shut += ["--dir", "/tmp/home", "--setenv", "HOME", "/tmp/home"]
    shut += ["--setenv", "PATH", f"{folder / 'bin'}:{os.environ['PATH']}"]
    return [*shut, "--chdir", str(repo), "--", *command]


def lost_file(command: list[str], repo: Path) -> str:
    """The lockfile, package.json or tsconfig that COMMAND needs and REPO does not have, or an empty string.

    Only what its words make certain: a command that goes to another folder is not judged.
    """
    words = {word.partition("=")[0] for word in command}
    if words & ELSEWHERE or ("run" in words and "ci" in words):  # `npm run ci` is a script
        return ""
    needs = [files for needed, files in NEEDS if needed <= words]
    if "tsc" in words:
        named = [w for w in command if Path(w).name.startswith("tsconfig") and w.endswith(".json")]
        needs += [(name,) for name in named]
        if words <= {"npx", "tsc", "--noEmit"}:
            needs.append(("tsconfig.json",))
    return next((files[0] for files in needs if not any((repo / name).is_file() for name in files)), "")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--python", type=Path)
    args = parser.parse_args()
    env = {key: value for key, value in os.environ.items() if not (args.python and key in STEP_FILES)}
    for command in load_target(args.target)["setup"]:
        why = f"there is no {lost}" if (lost := lost_file(command, args.repo)) else ""
        try:
            if not why:
                done = subprocess.run(
                    shut_in(command, args.repo, args.python) if args.python else command,
                    cwd=args.repo,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    errors="replace",
                )
                show(done.stdout, f"--- {' '.join(command)}")
                if done.returncode:
                    why = f"it ended with {done.returncode}, and the log of this job says more"
        except OSError:
            why = f"{command[0]} is not installed or cannot be started"
        if why:
            stop(f"The target is not ready: its `setup` command `{' '.join(command)}` failed: {why}.")
    if args.python:
        # A step with the secret reads some of these files, and one could have become a link to what it may not show.
        git("restore", "--worktree", "--", ".", cwd=args.repo)


if __name__ == "__main__":
    main()
