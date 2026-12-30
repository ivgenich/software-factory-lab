"""How strong is the proof? Break the changed lines on purpose, one small break at a time, and run the proof again.

A break that no test notices marks behaviour nobody checks. That is information for the owner, never a reason to stop a
change: some breaks change nothing that matters, and code that is missing cannot be broken at all.
"""

from __future__ import annotations

import ast
import copy
import re
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from factory.common import git

MAX_BREAKS = 24
MAX_SECONDS = 600  # for all breaks of one change
LOGGING = {"debug", "info", "warning", "error", "exception", "critical", "log", "print"}
SWAPS: dict[type, type] = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.And: ast.Or,
    ast.Or: ast.And,
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.Div,
    ast.Div: ast.Mult,
}
EDGES = (ast.Lt, ast.LtE, ast.Gt, ast.GtE)
Found = tuple[int, ast.AST, str]  # the line, the node to replace, the new source


def changed_lines(repo: Path, path: str) -> set[int]:
    """The numbers of the lines the index adds to PATH or changes in it."""
    lines: set[int] = set()
    diff = git("diff", "--cached", "--no-renames", "--no-ext-diff", "-U0", "HEAD", "--", path, cwd=repo)
    for start, count in re.findall(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", diff, re.MULTILINE):
        lines.update(range(int(start), int(start) + int(count or 1)))
    return lines


def is_log(node: ast.AST) -> bool:
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        return False
    called = node.value.func
    return (called.attr if isinstance(called, ast.Attribute) else getattr(called, "id", "")) in LOGGING


def nodes(node: ast.AST) -> Iterator[ast.AST]:
    """Every node that does something: no annotation, no logging, no docstring."""
    yield node
    for name, value in ast.iter_fields(node):
        if name in ("annotation", "returns", "type_params"):
            continue
        for child in value if isinstance(value, list) else [value]:
            if isinstance(child, ast.AST) and not is_log(child):
                yield from nodes(child)


def swapped(node: ast.AST, **fields: Any) -> str:
    new = copy.copy(node)
    for name, value in fields.items():
        setattr(new, name, value)
    text = ast.unparse(new)
    return f"({text})" if isinstance(node, ast.expr) else text


def breaks_of(node: ast.AST) -> Iterator[Found]:
    """The small breaks of one node, the most telling first."""
    if isinstance(node, (ast.If, ast.While, ast.IfExp)):
        test = node.test
        same = isinstance(test, ast.Compare) and len(test.ops) == 1 and not isinstance(test.ops[0], EDGES)
        if not same and not isinstance(test, (ast.Constant, ast.UnaryOp)):  # these get the same break further down
            yield test.lineno, test, f"(not ({ast.unparse(test)}))"
    elif isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            if type(op) in SWAPS:
                ops = [SWAPS[type(op)]() if i == j else o for j, o in enumerate(node.ops)]
                yield node.comparators[i].lineno, node, swapped(node, ops=ops)
    elif isinstance(node, ast.BoolOp):
        for value in node.values[1:]:
            yield value.lineno, node, swapped(node, op=SWAPS[type(node.op)]())
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        yield node.lineno, node, f"({ast.unparse(node.operand)})"
    elif isinstance(node, (ast.BinOp, ast.AugAssign)) and type(node.op) in SWAPS:
        yield node.lineno, node, swapped(node, op=SWAPS[type(node.op)]())
    elif isinstance(node, ast.Return) and not isinstance(node.value, (ast.Constant, type(None))):
        yield node.lineno, node, "return None"
    elif isinstance(node, ast.Constant) and type(node.value) in (bool, int):
        yield node.lineno, node, str(not node.value if isinstance(node.value, bool) else node.value + 1)
    elif isinstance(node, (ast.Raise, ast.Continue, ast.Break)) or (
        isinstance(node, ast.Expr) and isinstance(node.value, (ast.Call, ast.Await))
    ):
        yield node.lineno, node, "pass"
    elif isinstance(node, ast.Assign) and not any(isinstance(t, (ast.Name, ast.Tuple)) for t in node.targets):
        yield node.lineno, node, "pass"


def replace(source: str, node: Any, text: str) -> str:
    """SOURCE with the text of NODE replaced. Python counts columns in UTF-8 bytes, and so does this."""
    rows = source.encode().splitlines(keepends=True)
    start = sum(map(len, rows[: node.lineno - 1])) + node.col_offset
    end = sum(map(len, rows[: node.end_lineno - 1])) + node.end_col_offset
    data = b"".join(rows)
    return (data[:start] + text.encode() + data[end:]).decode()


def shown(source: str, node: Any, text: str) -> dict[str, str]:
    """The break for a reader: the whole code of its lines before and after, as one line each."""
    whole = "\n".join(source.splitlines()[node.lineno - 1 : node.end_lineno])
    part = ast.get_source_segment(source, node) or ""
    before = len(source.splitlines()[node.lineno - 1].encode()[: node.col_offset].decode())
    after = whole[:before] + text + whole[before + len(part) :]
    return {"was": " ".join(whole.split()), "now": "(removed)" if text == "pass" else " ".join(after.split())}


def breaks(source: str, lines: set[int]) -> list[dict[str, Any]]:
    """Every break on these lines that is still Python, as {line, was, now, source}."""
    found, seen = [], set()
    for node in nodes(ast.parse(source)):
        for line, part, text in breaks_of(node):
            new = replace(source, part, text) if line in lines else source
            if new in seen or new == source:
                continue
            try:
                compile(new, "broken", "exec", dont_inherit=True)
            except (SyntaxError, ValueError):
                continue
            seen.add(new)
            found.append({"line": line, **shown(source, part, text), "source": new})
    return found


def pick(rows: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """One break of every line, then a second of every line, up to the limit: the choice is the same every time."""
    count: dict[tuple[str, int], int] = {}
    ranked = []
    for row in rows:
        place = (row["path"], row["line"])
        count[place] = count.get(place, 0) + 1
        ranked.append((count[place], *place, len(ranked), row))
    return [row[-1] for row in sorted(ranked, key=lambda r: r[:4])[:limit]]


def strength(
    repo: Path,
    paths: list[str],
    run: Callable[[], Any],
    clock: Callable[[], float] = time.monotonic,
    seconds: float = MAX_SECONDS,
) -> Any:
    """Try the breaks in PATHS. RUN runs the proof and returns what failed; a break is noticed when that changes.

    REPO holds the change in its index and its files, and is put back after every break.
    """
    rows = [
        {"path": path, **row}
        for path in paths
        for row in breaks((repo / path).read_text("utf-8"), changed_lines(repo, path))
    ]
    chosen, start, usual = pick(rows, MAX_BREAKS), clock(), run()
    tried, unnoticed = 0, []
    for row in chosen:
        if clock() - start > seconds:
            break
        file = repo / row["path"]
        try:
            file.write_text(row["source"], "utf-8")
            noticed = run() != usual
        finally:
            git("restore", "--worktree", "--", ".", cwd=repo)
        tried += 1
        if not noticed:
            unnoticed.append({key: row[key] for key in ("path", "line", "was", "now")})
    return {"possible": len(rows), "tried": tried, "unnoticed": unnoticed, "seconds": round(clock() - start)}
