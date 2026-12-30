"""Shared helpers: the target's settings, GitHub's REST API and git."""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.github.com"


def settings_dir() -> Path:
    """Where the settings of the targets are: here, or in the target itself when it runs the line in its own Actions."""
    return Path(os.environ.get("TARGET_DIR") or ROOT / "targets")


def load_target(name: str) -> dict[str, Any]:
    if not name.replace("-", "").replace("_", "").isalnum():
        raise ValueError(f"bad target name: {name!r}")
    return json.loads((settings_dir() / f"{name}.json").read_text("utf-8"))


def branch_for(issue: int) -> str:
    return f"factory/issue-{issue}"


def git(*args: str, cwd: Path, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=False)
    if done.returncode:
        raise RuntimeError(f"git {args[0]} failed: {done.stderr.strip()[:500]}")
    return done.stdout


class GitHub:
    """The few REST calls the factory makes, all on one repository."""

    def __init__(self, repo: str, token: str) -> None:
        self.repo, self.token = repo, token

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        request = urllib.request.Request(
            f"{API}/repos/{self.repo}/{path}",
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "factory",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                return json.loads(answer.read() or b"null")
        except urllib.error.HTTPError as error:
            raise RuntimeError(f"GitHub answered {error.code} to {method} {path}") from error

    def pages(self, path: str) -> list[Any]:
        rows: list[Any] = []
        joiner = "&" if "?" in path else "?"
        for page in range(1, 11):
            part = self.call("GET", f"{path}{joiner}per_page=100&page={page}")
            rows += part
            if len(part) < 100:
                return rows
        raise RuntimeError(f"more than 1000 rows in {path}")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", "utf-8")


def set_output(**values: str) -> None:
    """Give later jobs a value. Every value here is made by our scripts and has one line."""
    target = os.environ.get("GITHUB_OUTPUT")
    lines = "".join(f"{key}={value}\n" for key, value in values.items())
    if any("\n" in value or "\r" in value for value in values.values()):
        raise ValueError("an output may not hold a line break")
    if target:
        with open(target, "a", encoding="utf-8") as out:
            out.write(lines)
    else:
        print(lines, end="")
