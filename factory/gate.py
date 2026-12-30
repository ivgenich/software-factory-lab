"""The gate: reads a patch as text and says what is wrong with it. It never runs anything from the patch."""

from __future__ import annotations

import fnmatch
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from factory.common import HIDDEN, git
from factory.report import code

ALWAYS_FORBIDDEN = [".github/**", ".factory/**"]  # what decides about a change may not be part of it
MAX_LINE = 2_000  # characters; a longer one hides what is at its end
MAX_BYTES = 200_000
REGULAR_MODES = {"000000", "100644", "100755"}
SECRET = re.compile(
    r"sk-ant-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)


def matches(path: str, patterns: list[str]) -> bool:
    """fnmatch, without letter case, so .GitHub/ is .github/ on every file system."""
    return any(fnmatch.fnmatchcase(path.lower(), pattern.lower()) for pattern in patterns)


def apply_patch(patch: Path, repo: Path) -> None:
    """Put the patch into REPO's index and files. git itself refuses paths outside the repository."""
    git("apply", "--index", "--binary", "--whitespace=nowarn", str(patch.resolve()), cwd=repo)


def changed_files(repo: Path) -> list[dict[str, Any]]:
    """What the index changes against HEAD: git's own reading of the patch, not ours."""
    raw = git("diff", "--cached", "--raw", "--no-renames", "--abbrev=40", "-z", "HEAD", cwd=repo).split("\0")
    counts = {}
    for row in git("diff", "--cached", "--numstat", "--no-renames", "-z", "HEAD", cwd=repo).split("\0"):
        if row:
            added, removed, path = row.split("\t", 2)
            counts[path] = None if added == "-" else int(added) + int(removed)
    files = []
    for meta, path in zip(raw[::2], raw[1::2], strict=False):
        old_mode, new_mode, _, _, status = meta.lstrip(":").split()
        files.append({"path": path, "old": old_mode, "new": new_mode, "status": status, "lines": counts.get(path)})
    return files


def added_lines(path: str, repo: Path) -> list[tuple[int, str]]:
    """The lines the index adds to PATH, with their numbers. Only a line feed ends one, whatever else is in it."""
    command = ["git", "--literal-pathspecs", "diff", "--cached", "--no-renames", "-U0", "HEAD", "--", path]
    diff = subprocess.run(command, cwd=repo, check=True, capture_output=True).stdout.decode("utf-8")
    number, rows = 0, []
    for row in diff.split("\n"):
        if place := re.match(r"@@ -\S+ \+(\d+)", row):
            number = int(place[1])
        elif number and row.startswith("+"):
            rows.append((number, row[1:]))
            number += 1
    return rows


def hidden(file: dict[str, Any], rows: list[tuple[int, str]], repo: Path) -> list[str]:
    """What a person reading the change would not see in its new lines, or in the name of a new file.

    The line ends of Windows and a byte order mark may stay in a file that has them already.
    """
    path, found = file["path"], []
    if file["status"] == "A" and (odd := re.search(rf"{HIDDEN.pattern}|[\t\r\n]", path)):
        found.append(f"the name of {code(path)} holds the hidden character U+{ord(odd[0]):04X}")
    old = b""
    if file["status"] != "A":
        show = ["git", "show", f"HEAD:{path}"]
        old = subprocess.run(show, cwd=repo, check=True, capture_output=True).stdout
    places = []
    for number, row in rows:
        if file["status"] == "A" or b"\r\n" in old:
            row = row.removesuffix("\r")
        if number == 1 and old.startswith(b"\xef\xbb\xbf"):
            row = row.removeprefix("\ufeff")
        places += [f"line {number} U+{ord(odd[0]):04X}" for odd in re.finditer(rf"{HIDDEN.pattern}|\r", row)]
    if places:
        more = f" and {len(places) - 5} more" if len(places) > 5 else ""
        found.append(f"{code(path)} gets hidden characters: {', '.join(places[:5])}{more}")
    return found


def problems(files: list[dict[str, Any]], added_text: str, target: dict[str, Any]) -> list[str]:
    found = []
    if not files:
        return ["the patch changes nothing"]
    if len(files) > target["max_files"]:
        found.append(f"{len(files)} files changed, the limit is {target['max_files']}")
    total = sum(file["lines"] or 0 for file in files)
    if total > target["max_changed_lines"]:
        found.append(f"{total} lines changed, the limit is {target['max_changed_lines']}")
    for file in files:
        path = file["path"]
        if matches(path, [*ALWAYS_FORBIDDEN, *target["forbidden_paths"]]) and not matches(
            path, target["allowed_exceptions"]
        ):
            found.append(f"{code(path)} may not be changed by the factory")
        if {file["old"], file["new"]} - REGULAR_MODES:
            found.append(f"{code(path)} is a link or a submodule")
        elif file["new"] == "100755" and file["old"] != "100755":
            found.append(f"{code(path)} becomes executable")
        if file["lines"] is None:
            found.append(f"{code(path)} is a binary file")
        if file["status"] == "D" and matches(path, target["test_paths"]):
            found.append(f"{code(path)} is a test module and was deleted")
    if not any(matches(f["path"], target["test_paths"]) and f["status"] in "AM" for f in files):
        found.append("no test module was added or changed")
    if any(len(row) > MAX_LINE for row in added_text.split("\n")):
        found.append(f"a line is longer than {MAX_LINE} characters")
    if SECRET.search(added_text):
        found.append("a line looks like a secret")
    return found


def check(patch: Path, repo: Path, target: dict[str, Any]) -> list[str]:
    """Apply PATCH to the clean checkout REPO and return the problems. REPO keeps the change in its index."""
    if not patch.exists() or patch.stat().st_size == 0:
        return ["there is no patch"]
    if patch.stat().st_size > MAX_BYTES:
        return [f"the patch has more than {MAX_BYTES} bytes"]
    try:
        apply_patch(patch, repo)
    except RuntimeError as error:
        return [f"the patch does not apply: {error}"]
    files = changed_files(repo)
    added = [(file, added_lines(file["path"], repo)) for file in files if file["status"] != "D"]
    found = problems(files, "\n".join(row for _, rows in added for _, row in rows), target)
    return found + [problem for file, rows in added for problem in hidden(file, rows, repo)]


def scratch() -> tempfile.TemporaryDirectory[str]:
    return tempfile.TemporaryDirectory(prefix="factory-")
