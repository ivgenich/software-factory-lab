"""Shared helpers: the target's settings, GitHub's REST API and git."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import secrets
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, NoReturn

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.github.com"
JSON = "application/vnd.github+json"
WAITS = (2, 8)  # seconds before a read is tried again
# What a person does not see and a model or a program does: control characters, text direction, zero width, tags and
# blank letters. Two kinds stay where they do their work: a joiner between two emoji or two letters of a script that
# needs it (Persian, Hindi), and one emoji style mark after a symbol. Elsewhere, or in a row, they can carry a message.
_JOINED = "\u0600-\u1cff\u2190-\u2bff\U0001f000-\U0001faff"
_SYMBOL = "\xa9\xae\u2010-\u2027\u2030-\u205e\u2100-\u2bff\u3030\u303d\u3297\u3299\U0001f000-\U0001faff"
HIDDEN = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\xad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b\u200e\u200f"
    "\u2028-\u202e\u2060-\u206f\u3164\ufe00-\ufe0d\ufeff\uffa0\ufff9-\ufffb\U0001d173-\U0001d17a\U000e0000-\U000e0fff]"
    f"|(?<![{_JOINED}\ufe0f])[\u200c\u200d]|[\u200c\u200d](?![{_JOINED}])"
    f"|(?<![{_SYMBOL}])(?:(?<![#*0-9])[\ufe0e\ufe0f]|[\ufe0e\ufe0f](?!\u20e3))"
)
# What the target's own code must not see. It cannot write GitHub's files for later steps, and the other names are ours:
# a target can use them for something else, and with our PYTHONPATH it could load our modules in place of its own.
STEP_FILES = ("GITHUB_ENV", "GITHUB_PATH", "GITHUB_OUTPUT", "GITHUB_STATE", "GITHUB_STEP_SUMMARY")
OURS = ("TARGET", "TARGET_DIR", "ROLE", "PROMPT", "MODEL", "EFFORT", "BUDGET_USD", "MAX_TURNS")
OURS += ("FACTORY_JAIL", "CLAUDE_CODE_VERSION", "PYTHONPATH")
SETTINGS: dict[str, type] = {
    "repo": str,
    "owner": str,
    "app_login": str,
    "python": str,
    "rules_file": str,
    "release_note_language": str,
    "setup": list,
    "base_branch_pattern": str,
    "forbidden_paths": list,
    "allowed_exceptions": list,
    "test_paths": list,
    "max_files": int,
    "max_changed_lines": int,
    "test_command": list,
    "test_cwd": str,
    "checks": list,
}
NODE = {name: {"node": str, "review_test_name": str, "code_suffixes": list} for name in ("jest", "vitest")}
MORE: dict[str, dict[str, type]] = {"unittest": {}, "pytest": {"review_test_name": str}, **NODE}  # by "test_format"
KNOWN = {*SETTINGS, *(key for more in MORE.values() for key in more)}
KNOWN |= {"test_format", "test_build", "suite_minutes", "triage_setup"}  # may be missing


def target_env(also: tuple[str, ...] = STEP_FILES) -> dict[str, str]:
    """The environment for a command of the target."""
    return {key: value for key, value in os.environ.items() if key not in (*OURS, *also)}


def visible(text: str) -> str:
    """The text without what a person reading it would not see."""
    return HIDDEN.sub("", text)


def show(text: str, head: str = "") -> None:
    """Print text of an agent, or of code from outside, so that neither GitHub nor a reader takes it for ours.

    GitHub obeys "::error::" at the start of a line and "##[error]" anywhere. A random word switches this off and on.
    HEAD is our own line above the text. Each line of the text starts with a bar, so it cannot look like one of ours.
    """
    pause = secrets.token_hex(16)
    first = [" ".join(visible(head).split())] if head else []
    rows = [*first, *(f"| {visible(row)}" for row in text.splitlines())]
    print("\n".join([f"::stop-commands::{pause}", *rows, f"::{pause}::"]), flush=True)


def stop(why: str) -> NoReturn:
    """End this job with a reason the owner sees on the run's page, not only in the log."""
    text = " ".join(why.split())
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::error::{text.replace('%', '%25')}")
        set_output(why=text)
    raise SystemExit(text)


def wrong_settings(target: dict[str, Any]) -> list[str]:
    """What is missing or cannot work in a target's settings."""
    form = target.get("test_format", "unittest")
    if not isinstance(form, str) or form not in MORE:
        return [f"`test_format` is {form!r}, which is not supported: it has to be {' or '.join(MORE)}"]
    found = []
    for key in sorted(set(target) - KNOWN):
        close = difflib.get_close_matches(key, KNOWN - set(target), 1)
        found.append(f"`{key}` is no setting" + (f", did you mean `{close[0]}`?" if close else ""))
    found += [
        f"`{key}` is missing or is not a {kind.__name__}"
        for key, kind in (SETTINGS | MORE[form]).items()
        if not isinstance(target.get(key), kind) and not (form in NODE and key == "test_cwd")
    ]
    if found:
        return found
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", target["repo"]):
        found.append("`repo` is not OWNER/NAME")
    try:
        re.compile(target["base_branch_pattern"])
    except re.error as error:
        found.append(f"`base_branch_pattern` is no regular expression: {error}")
    version = re.fullmatch(r"3\.(\d+)", target["python"])
    if not version or int(version[1]) < 12:
        found.append("`python` has to be 3.12 or later: the factory's own scripts run on it too")
    for key in ("setup", "checks", "test_build"):
        if not all(isinstance(c, list) and c and all(isinstance(p, str) for p in c) for c in target.get(key, [])):
            found.append(f"`{key}` has to be a list of commands, each a list of words")
    endings = target.get("code_suffixes", [])
    if not isinstance(endings, list) or not all(isinstance(ending, str) and ending for ending in endings):
        found.append("`code_suffixes` has to be a list of endings, such as .py")
    minutes = target.get("suite_minutes", 0)
    if type(minutes) is not int or not 0 <= minutes <= 15:
        found.append("`suite_minutes` has to be a whole number from 0 to 15")
    if not isinstance(target.get("triage_setup", True), bool):
        found.append("`triage_setup` has to be true or false")
    if not target["test_paths"]:
        found.append("`test_paths` is empty")
    words = " ".join(map(str, target["test_command"]))
    needed = ("{name}",) if form == "unittest" else ("{path}", "{report}")
    found += [f"`test_command` does not say where the test's {word} goes" for word in needed if word not in words]
    if "{number}" not in target.get("review_test_name", "{number}"):
        found.append("`review_test_name` does not say where the {number} of the finding goes")
    found += [
        f"`test_command` runs {name}, so `test_format` has to be {name}"
        for name in ("pytest", "vitest")
        if name != form and re.search(rf"(?:^|[\s/]){name}(?![\w-])", words)
    ]
    return found


def settings_dir() -> Path:
    """Where the settings of the targets are: here, or in the target itself when it runs the line in its own Actions."""
    return Path(os.environ.get("TARGET_DIR") or ROOT / "targets")


def load_target(name: str) -> dict[str, Any]:
    if not name.replace("-", "").replace("_", "").isalnum():
        raise ValueError(f"bad target name: {name!r}")
    file = settings_dir() / f"{name}.json"
    if not file.is_file():
        stop(f"There are no settings for {name}: {file.parent.name}/{name}.json does not exist.")
    try:
        target = json.loads(file.read_text("utf-8"))
    except ValueError as error:
        stop(f"{name}.json cannot be read as JSON: {error}.")
    if not isinstance(target, dict):
        stop(f"{name}.json has to hold one object with the settings.")
    found = wrong_settings(target)
    if not (settings_dir() / f"{name}.md").exists():
        found.append(f"{name}.md, the notes for the agents, does not exist")
    if found:
        stop(f"{name}.json cannot be used: {'; '.join(found)}.")
    return target


def spent(answer: dict[str, Any]) -> dict[str, Any]:
    """What an agent used and how it ended, from Claude Code's answer. What the answer does not say is None.

    Its "usage" is 0 after a spent budget, so the tokens come from "modelUsage", which has a row for each model.
    "refused_calls" are the commands and file reads that Claude Code did not let the agent do.
    """
    good = not answer.get("is_error", True) and answer.get("subtype") == "success"
    failed = "error" if answer.get("subtype") in (None, "success") else str(answer["subtype"])
    models = answer.get("modelUsage")
    models = models if isinstance(models, dict) and all(isinstance(row, dict) for row in models.values()) else {}
    names = {
        "input": "inputTokens",
        "output": "outputTokens",
        "cache_read": "cacheReadInputTokens",
        "cache_write": "cacheCreationInputTokens",
    }
    tokens = {name: [row.get(key) for row in models.values()] for name, key in names.items()}
    refused = answer.get("permission_denials")
    return {
        "cost_usd": answer.get("total_cost_usd"),
        "turns": answer.get("num_turns"),
        "ended": "success" if good else failed if answer else "no_answer",  # none is left when its time was up
        "duration_ms": answer.get("duration_ms"),
        "refused_calls": len(refused) if isinstance(refused, list) else None,
        "models": sorted(models) or None,
        "tokens": {n: sum(v) if v and all(type(x) is int for x in v) else None for n, v in tokens.items()},
        "claude_code": os.environ.get("CLAUDE_CODE_VERSION") or None,
    }


def branch_for(issue: int) -> str:
    return f"factory/issue-{issue}"


def git(*args: str, cwd: Path, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=False)
    if done.returncode:
        raise RuntimeError(f"git {args[0]} failed: {done.stderr.strip()[:500]}")
    return done.stdout


class GitHubError(RuntimeError):
    def __init__(self, code: int, text: str) -> None:
        super().__init__(text)
        self.code = code


def reason(error: urllib.error.HTTPError) -> str:
    """GitHub's own words about an error, short and on one line."""
    try:
        said = json.loads(error.read())
        more = [str(e.get("message") or e.get("code") or "") if isinstance(e, dict) else str(e) for e in said["errors"]]
    except (KeyError, TypeError):
        more = []
    except (OSError, ValueError):
        return ""
    return " ".join(" ".join([str(said.get("message", "")), *more]).split())[:300] if isinstance(said, dict) else ""


class GitHub:
    """The few REST calls the factory makes, all on one repository."""

    def __init__(self, repo: str, token: str) -> None:
        self.repo, self.token = repo, token

    def call(self, method: str, path: str, body: dict[str, Any] | None = None, accept: str = JSON) -> Any:
        """GitHub's answer: a value, or the text itself when ACCEPT asks for something else than JSON."""
        request = urllib.request.Request(
            f"{API}/repos/{self.repo}/{path}",
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={
                "Accept": accept,
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "factory",
            },
        )
        # Only a read is tried again: a write that failed on the way back may have happened.
        for wait in (*WAITS, None) if method == "GET" else (None,):
            try:
                with urllib.request.urlopen(request, timeout=30) as answer:
                    data = answer.read()
                    return json.loads(data or b"null") if accept == JSON else data.decode("utf-8")
            except urllib.error.HTTPError as error:
                if wait is None or (error.code != 429 and error.code < 500):
                    said = reason(error)
                    text = f"GitHub answered {error.code} to {method} {path}" + (f": {said}" if said else "")
                    raise GitHubError(error.code, text) from error
            except OSError as error:
                if wait is None:
                    raise GitHubError(0, f"GitHub did not answer {method} {path}: {type(error).__name__}") from error
            time.sleep(wait)
        raise AssertionError("not reached")

    def find(self, path: str) -> Any:
        """What is at PATH, or None when nothing is."""
        try:
            return self.call("GET", path)
        except GitHubError as error:
            if error.code == 404:
                return None
            raise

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
    """The whole file or none of it: a value that cannot be written leaves the earlier file as it was."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f"{path.name}.part")
    draft.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", "utf-8", "backslashreplace")
    draft.replace(path)


def sha256(path: Path) -> str | None:
    """What names a patch: the scripts write it into every file that judges one, and publish.py compares."""
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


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
