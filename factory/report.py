"""The words of the pull request and of the one issue comment. The agent's words are cleaned first."""

from __future__ import annotations

import re
from typing import Any

MARK = "<!-- factory-run -->"


def clean(text: Any, limit: int = 1200) -> str:
    """Agent text without HTML, images or mentions, so it cannot notify people, load a page or close an issue."""
    value = str(text or "").replace("\r", "")
    value = re.sub(r"!\[", "[", value).replace("<", "&lt;")
    value = re.sub(r"@(?=\w)", "@\u200b", value)
    value = re.sub(r"(?i)\b(fix(?:e[sd])?|close[sd]?|resolve[sd]?)(:?\s+)(?=\S*#\d|https?://)", r"\1\2issue ", value)
    return value if len(value) <= limit else value[:limit] + " [cut]"


def line(text: Any, limit: int = 300) -> str:
    return " ".join(clean(text, limit).split()).replace("|", "\\|")


def bullets(rows: list[Any], empty: str) -> str:
    return "\n".join(f"- {line(row)}" for row in rows) or f"- {empty}"


def money(run: dict[str, Any]) -> str:
    cost = run.get("cost_usd")
    return "unknown" if cost is None else f"${cost:.2f} (Claude Code's estimate)"


def pr_title(result: dict[str, Any], issue: int) -> str:
    return f"{line(result.get('title') or 'Factory change', 70)} (#{issue})"


def passes(proof: dict[str, Any]) -> str:
    already = len(proof.get("failed_already", []))
    return "NO" if not proof["passes_after"] else f"yes, except {already} that failed before too" if already else "yes"


def pr_body(result: dict[str, Any], verify: dict[str, Any], run: dict[str, Any], issue: int, run_url: str) -> str:
    needs = [f"| {line(r['requirement'])} | {line(r['test']) or 'no test'} |" for r in result.get("requirements", [])]
    proof = [f"| `{p['module']}` | {'yes' if p['fails_before'] else 'NO'} | {passes(p)} |" for p in verify["proof"]]
    checks = [f"- {'passed' if c['passed'] else 'FAILED'}: `{c['command']}`" for c in verify["checks"]]
    return "\n".join(
        [
            MARK,
            "## What and why",
            "",
            clean(result.get("summary")),
            "",
            "## Linked issue",
            "",
            f"For #{issue}. The factory never closes an issue or merges.",
            "",
            "## Requirement and the test that proves it",
            "",
            "| Requirement | Test |",
            "| --- | --- |",
            *needs,
            "",
            "## Proof, run by the factory",
            "",
            "| Test module | Fails on the old code | Passes on the new code |",
            "| --- | --- | --- |",
            *proof,
            "",
            *checks,
            "",
            "## Assumptions",
            "",
            bullets(result.get("assumptions", []), "none"),
            "",
            "## Not checked",
            "",
            bullets(result.get("not_checked", []), "nothing reported by the agent"),
            "",
            f"One agent wrote this and nobody has reviewed it yet. Cost: {money(run)}. [Run]({run_url})",
        ]
    )


def comment(outcome: str, detail: str, run: dict[str, Any], run_url: str) -> str:
    return f"{MARK}\n{outcome}\n\n{detail}\n\nCost: {money(run)}. [Run]({run_url})"
