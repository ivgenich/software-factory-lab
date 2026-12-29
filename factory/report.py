"""The words of the pull request and of the one issue comment. The agent's words are cleaned first."""

from __future__ import annotations

import re
from typing import Any

MARK = "<!-- factory-run -->"
STOPPED = "<!-- factory-stopped -->"  # on the comment of a run that ended without a pull request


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


def code(text: Any, limit: int = 200) -> str:
    """Text from the change as code: nothing in it is HTML, a link or a mention."""
    value = " ".join(str(text).split()).replace("`", "'").replace("|", "\\|")
    return f"`{value if len(value) <= limit else value[:limit] + ' [cut]'}`"


def strength(found: dict[str, Any]) -> list[str]:
    """What the proof did not notice when the factory broke the change on purpose."""
    if found.get("error") or "tried" not in found:
        return ["Not measured: the check itself failed. That says nothing about the change."]
    if not found["tried"]:
        return ["The changed lines hold nothing this check can break, so it says nothing about the tests."]
    rows, tried = found["unnoticed"], found["tried"]
    some = f" (of {found['possible']} possible ones)" if tried < found["possible"] else ""
    first = f"The factory broke the changed lines in {tried} small ways, one at a time{some}, and ran the proof again."
    if not rows:
        return [f"{first} The tests noticed every one. Code that is missing cannot be found this way."]
    return [
        f"{first} The tests did not notice {len(rows)}. Each is a place no test in the proof checks, or a break that "
        "changes nothing that matters:",
        "",
        "| Place | Code | Broken, and the tests still passed |",
        "| --- | --- | --- |",
        *(
            f"| {code(row['path'] + ':' + str(row['line']))} | {code(row['was'])} | {code(row['now'])} |"
            for row in rows
        ),
    ]


def reviewed(review: dict[str, Any], repaired: bool) -> list[str]:
    """What the reviewer said and what became of it."""
    if not review.get("verdict"):
        return ["The reviewer gave no answer, so no second agent has checked this."]
    found = review["findings"]
    rows = [f"{f['severity']}, `{line(f['place']).replace('`', '')}`: {f['problem']}" for f in found]
    if review["verdict"] == "approve":
        first = "A second agent tried to break the change and found nothing that blocks it."
    elif repaired:
        first = (
            "A second agent found the problems below in the first version. The coder then went over them, and this "
            "version passed the same checks. It was not reviewed again: compare it with the list and with the "
            "assumptions above."
        )
    else:
        first = "A second agent found the problems below, and the repair did not pass the checks. THEY ARE STILL OPEN."
    return [first, "", *([bullets(rows, "")] if rows else [])]


def release_note(note: dict[str, Any]) -> list[str]:
    if note.get("visible") is None:
        return ["No answer, so there is no note. Write one if users will notice the change."]
    if not note["visible"]:
        return [f"None: users will not notice this change. {line(note['reason'])}"]
    return [clean(note["note"], 600), "", f"Why it says so: {line(note['reason'])}"]


def lessons(found: dict[str, Any]) -> list[str]:
    """What later runs should learn from what the checks missed. Only proposed here: nothing follows them yet."""
    if not found.get("answered"):
        return ["No answer, so nothing is proposed."]
    rows = []
    for row in found["lessons"]:
        rows += [
            f"- **{row['kind']}**: {line(row['lesson'], 400)}",
            f"  - Found: {line(row['finding'])}",
            f"  - Why it was missed: {line(row['missed'])}",
        ]
    return [clean(found["summary"], 600), "", *(rows or ["No lesson proposed."])]


def pr_body(
    result: dict[str, Any],
    verify: dict[str, Any],
    run: dict[str, Any],
    issue: int,
    run_url: str,
    review: dict[str, Any],
    repaired: bool,
    note: dict[str, Any],
    learned: dict[str, Any],
) -> str:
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
            "## Release note, for users",
            "",
            *release_note(note),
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
            "## Would the tests notice a mistake?",
            "",
            *strength(verify.get("strength", {})),
            "",
            "## Assumptions",
            "",
            bullets(result.get("assumptions", []), "none"),
            "",
            "## Not checked",
            "",
            bullets(result.get("not_checked", []), "nothing reported by the agent"),
            "",
            "## Review by a second agent",
            "",
            *reviewed(review, repaired),
            "",
            *(["## Proposed lessons", "", *lessons(learned), ""] if review.get("verdict") == "reject" else []),
            f"Agents wrote this and no person has read it yet. Cost: {money(run)}. [Run]({run_url})",
        ]
    )


def comment(outcome: str, detail: str, run: dict[str, Any], run_url: str, stopped: bool = False) -> str:
    mark = f"{MARK}{STOPPED}" if stopped else MARK
    return f"{mark}\n{outcome}\n\n{detail}\n\nCost: {money(run)}. [Run]({run_url})"


def said_before(body: str) -> str:
    """The words of such a comment, without its marks and its last line."""
    return body.replace("\r", "").replace(MARK, "").replace(STOPPED, "").rpartition("\n\nCost: ")[0].strip()
