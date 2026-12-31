"""The words of the pull request and of the one issue comment. The agent's words are cleaned first."""

from __future__ import annotations

import re
from typing import Any

from factory.common import visible

MARK = "<!-- factory-run -->"
STOPPED = "<!-- factory-stopped -->"  # on the comment of a run that ended without a pull request
# The two outcomes with a pull request; publish.py has the other three. NEEDS_REVIEW also stands in front of the title.
CHECKS_PASSED, NEEDS_REVIEW = "CHECKS_PASSED", "NEEDS_REVIEW"


def clean(text: Any, limit: int = 1200) -> str:
    """Agent text without HTML, images or mentions, so it cannot notify people, load a page or close an issue."""
    value = visible(str(text or "").replace("\r", ""))
    value = re.sub(r"!\[", "[", value).replace("<", "&lt;")
    value = re.sub(r"@(?=\w)", "@\u200b", value)
    value = re.sub(r"(?i)\b(fix(?:e[sd])?|close[sd]?|resolve[sd]?)(:?\s+)(?=\S*#\d|https?://)", r"\1\2issue ", value)
    return value if len(value) <= limit else value[:limit] + " [cut]"


def quoted(text: Any, limit: int = 1200) -> str:
    """Agent text of more than one line as a quote: a heading, a table or an open code block in it ends with it."""
    return "\n".join(f"> {row}".rstrip() for row in clean(text, limit).splitlines())


def line(text: Any, limit: int = 300) -> str:
    return " ".join(clean(text, limit).split()).replace("|", "\\|")


def bullets(rows: list[Any], empty: str) -> str:
    return "\n".join(f"- {line(row)}" for row in rows) or f"- {empty}"


def money(run: dict[str, Any]) -> str:
    cost, missing = run.get("cost_usd"), run.get("cost_missing") or []
    if cost is None:
        return "unknown"
    if missing:
        return f"at least ${cost:.2f} (Claude Code's estimate; no cost from {', '.join(missing)})"
    return f"${cost:.2f} (Claude Code's estimate)"


def pr_title(result: dict[str, Any], issue: int) -> str:
    return f"{line(result.get('title') or 'Factory change', 70)} (#{issue})"


def passes(proof: dict[str, Any]) -> str:
    already = len(proof.get("failed_already", []))
    if proof.get("all_skipped"):
        return "NO, every test was skipped"
    return "NO" if not proof["passes_after"] else f"yes, except {already} that failed before too" if already else "yes"


def failed_before(proof: dict[str, Any]) -> str:
    """How a module did on the old code. Files from before "evidence" existed only have a yes or no."""
    if proof["fails_before"]:
        return "yes"
    weaker = {"not_loaded_before": "it could not be loaded there", "not_finished_before": "it did not finish there"}
    return weaker.get(proof.get("evidence", ""), "NO")


def proven(verify: dict[str, Any]) -> str:
    """The kind of evidence, see evidence.py. Files from before "evidence" existed only have a yes or no."""
    old = "failed_before" if any(p["fails_before"] for p in verify.get("proof", [])) else "none"
    return verify.get("evidence") or old


def names(tests: list[str], limit: int = 5) -> str:
    more = f" and {len(tests) - limit} more" if len(tests) > limit else ""
    return ", ".join(code(test) for test in tests[:limit]) + more


WEAKER = {
    "not_loaded_before": "The new tests could not be loaded or set up on the old code. That is normal when they use "
    "something this change adds, but it does not show that a behaviour was wrong before.",
    "not_finished_before": "The new tests did not run to their end on the old code, so none of them is known to fail "
    "there.",
}


def evidence(verify: dict[str, Any]) -> list[str]:
    """What the proof rests on, and what happened to the tests that were there before."""
    kind, proof, rows = verify.get("evidence"), verify["proof"], []
    if kind == "failed_before":
        tests = [test for p in proof for test in p["proven_by"]]
        rows.append(
            f"Failed on the old code and pass now: {names(tests)}. This shows that these tests notice the change, not "
            "that the whole issue is solved. A test that uses something this change adds fails on the old code for "
            "that reason alone."
        )
    elif kind in WEAKER:
        rows.append(f"**WEAKER EVIDENCE: no test ran and failed on the old code.** {WEAKER[kind]}")
    fewer, other = [], []
    for row in verify.get("changed_tests", []):
        then, now = row["assertions_before"], row["assertions_now"]
        (fewer if now < then else other).append(f"{row['test']} ({then} to {now})" if now < then else row["test"])
    for words, tests in (
        ("UNSTABLE, two runs of the new code differ", [test for p in proof for test in p.get("unstable", [])]),
        ("Tests this change removes or renames", verify.get("removed_tests", [])),
        ("Old tests that ran before and are SKIPPED now", verify.get("skipped_now", [])),
        ("Old tests with fewer assertions now, by their text", fewer),
        ("Other old tests whose body changed", other),
    ):
        if tests:
            rows.append(f"{words}: {names(tests)}.")
    return [line for row in rows for line in (row, "")]


def code(text: Any, limit: int = 200) -> str:
    """Text from the change as code: nothing in it is HTML, a link or a mention."""
    value = " ".join(visible(str(text)).split()).replace("`", "'").replace("|", "\\|")
    return f"`{value if len(value) <= limit else value[:limit] + ' [cut]'}`"


def strength(found: dict[str, Any]) -> list[str]:
    """What the proof did not notice when the factory broke the change on purpose."""
    if found.get("skipped"):
        return [f"Not measured: {found['skipped']}. That says nothing about the change."]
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


def suite(found: dict[str, Any]) -> list[str]:
    """The target's whole suite on both sides. Nothing here decided whether there is a pull request."""
    if "old_code" not in found:
        return [f"Not run: {found['reason']}. That says nothing about the change."]
    rows = ["| Code | Modules that ended | Passed | Failed | Skipped |", "| --- | --- | --- | --- | --- |"]
    for key, name in (("old_code", "without the change"), ("new_code", "with the change")):
        one = found[key]
        rows.append(
            f"| {name} | {one['finished']} of {one['modules']} | {one['passed']} | {one['failed']} | {one['skipped']} |"
        )
    if found["state"] in ("timed_out", "unreadable"):
        return [*rows, "", f"No comparison: {found['reason']}. That says nothing about the change."]
    broken, missing = found["fails_now"], found["not_compared"]
    said = f"**FAILS NOW AND DID NOT BEFORE: {names(broken, 10)}.**" if broken else "Nothing fails that did not before."
    rows += ["", said]
    for words, tests in (
        ("Failed before too", found["failed_already"]),
        ("Failed with the change once, and passed when run again", found["unstable"]),
        (f"NOT COMPARED, for the limit of {found['limit']} seconds for each side", missing),
    ):
        if tests:
            rows += ["", f"{words}: {names(tests)}."]
    return [*rows, "", "This only informs: it did not decide whether this pull request was opened."]


def shown(row: dict[str, Any], after: dict[str, Any], repaired: bool) -> str:
    """What a script saw when it ran the reviewer's test of one finding. Empty when nothing was run."""
    if not row:
        return ""
    if row["state"] != "shown":
        return f" No test shows this: {row['reason'] or 'its test passes'}."
    old = {"passed": ", and passed on the old code", "failed": ", as on the old code"}.get(row.get("before", ""), "")
    text = f" The factory ran a test that shows this: it failed{old}."
    if not repaired:
        return text
    now = {"gone": "it passes now", "shown": "IT STILL FAILS"}.get(after.get("state", ""), "its result is not clear")
    return f"{text} After the repair {now}."


def needs_review(
    review: dict[str, Any], repaired: bool, verify: dict[str, Any], result: dict[str, Any]
) -> dict[str, str]:
    """What a person has to decide about a change that passed, by a fixed word for each. Empty for CHECKS_PASSED.

    Only what bears on this change and that a person can settle. What says nothing about it, such as a suite that was
    too long to compare or breaks that were not tried, stands in its section and marks nothing.
    """
    found = {}
    # The reviewer approved, and then its own test showed that one of its notes is true: see review.promoted().
    noted = review.get("promoted") and len(review["promoted"]) == sum(
        f["severity"] == "blocking" for f in review["findings"]
    )
    if review.get("verdict") != "approve" and repaired:
        first = "A test showed one of the reviewer's notes on" if noted else "The reviewer blocked"
        found["repair_not_reviewed"] = (
            f"{first} the first version. This is the coder's repair of it: it passed the checks, but it "
            "was not reviewed again."
        )
    elif review.get("verdict") != "approve":
        first = "A test shows one of the reviewer's notes on" if noted else "The reviewer blocked"
        found["review_blocked"] = (
            f"{first} this change, and no repair of it passed the checks. What it found is still open."
        )
    for name, yes, words in (
        ("weaker_evidence", proven(verify) != "failed_before", "No test is known to run and fail on the old code."),
        (
            "suite_fails_now",
            (verify.get("suite") or {}).get("fails_now"),
            "Tests of the target's whole suite fail now and did not before.",
        ),
        (
            "unstable_tests",
            any(p.get("unstable") for p in verify.get("proof", [])),
            "Changed tests gave different results in two runs of the same code.",
        ),
        (
            "tests_lost",
            verify.get("removed_tests") or verify.get("skipped_now"),
            "Old tests are removed, renamed or skipped now.",
        ),
        (
            "requirement_without_test",
            any(not str(r.get("test") or "").strip() for r in result.get("requirements", [])),
            "The coder names no test for at least one requirement.",
        ),
    ):
        if yes:
            found[name] = words
    return found


def banner(needs: dict[str, str], verify: dict[str, Any], review: dict[str, Any]) -> str:
    """The outcome at the top of a pull request."""
    if needs:
        return f"> **{NEEDS_REVIEW}: review this yourself before you merge it.** {' '.join(needs.values())}"
    compared = "suite" not in verify or verify["suite"].get("state") == "compared"
    return (
        f"> **{CHECKS_PASSED}.** A test that failed on the old code passes now, the target's checks pass, and a second "
        "agent found nothing that blocks the change. None of this replaces your own review."
        + ("" if compared else " The target's whole test suite was not, or not wholly, compared: see below.")
        + (" The second agent could not run all it wanted to: see below." if review.get("refused_calls") else "")
    )


def reviewed(
    review: dict[str, Any], repaired: bool, proof: dict[str, Any] | None = None, after: dict[str, Any] | None = None
) -> list[str]:
    """What the reviewer said, whether it could do its work, whether its tests show it, and what became of it."""
    found = review["findings"]
    states, later = ({r["finding"]: r for r in (p or {}).get("findings", [])} for p in (proof, after))
    rows = [
        f"- {f['severity']}, `{line(f['place']).replace('`', '')}`: {line(f['problem'])}"
        + (" The reviewer called this a note." if n in review.get("promoted", []) else "")
        + (shown(states.get(n, {}), later.get(n, {}), repaired) if f["severity"] == "blocking" else "")
        for n, f in enumerate(found, 1)
    ]
    if review["verdict"] == "approve":
        first = "A second agent tried to break the change and found nothing that blocks it."
    elif repaired:
        first = (
            "A second agent found the problems below in the first version. The coder then went over them, and this "
            "version passed the same checks. It was not reviewed again: compare it with the list and with the "
            "assumptions above."
        )
    else:
        first = "A second agent found the problems below, and no repair passed the checks. THEY ARE STILL OPEN."
    said = [first, ""]
    if refused := review.get("refused_calls"):
        why = "so it may not have checked all it wanted to"
        said += [f"**Claude Code refused {refused} of its commands or file reads**, {why}.", ""]
    if review.get("summary"):
        said += ["In its own words:", "", quoted(review["summary"]), ""]
    return [*said, *rows]


def release_note(note: dict[str, Any]) -> list[str]:
    if note.get("visible") is None:
        return ["No answer, so there is no note. Write one if users will notice the change."]
    if not note["visible"]:
        return [f"None: users will not notice this change. {line(note['reason'])}"]
    return [quoted(note["note"], 600), "", f"Why it says so: {line(note['reason'])}"]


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
    return [quoted(found["summary"], 600), "", *(rows or ["No lesson proposed."])]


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
    seen: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> str:
    asked = [f"| {line(r['requirement'])} | {line(r['test']) or 'no test'} |" for r in result.get("requirements", [])]
    proof = [f"| {code(p['module'])} | {failed_before(p)} | {passes(p)} |" for p in verify["proof"]]
    checks = [f"- {'passed' if c['passed'] else 'FAILED'}: {code(c['command'])}" for c in verify["checks"]]
    return "\n".join(
        [
            MARK,
            banner(needs_review(review, repaired, verify, result), verify, review),
            "",
            "## What and why",
            "",
            quoted(result.get("summary")),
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
            *asked,
            "",
            "## Proof, run by the factory",
            "",
            "| Test module | Fails on the old code | Passes on the new code |",
            "| --- | --- | --- |",
            *proof,
            "",
            *checks,
            "",
            *evidence(verify),
            "## Would the tests notice a mistake?",
            "",
            *strength(verify.get("strength", {})),
            "",
            *(["## The target's whole test suite", "", *suite(verify["suite"]), ""] if verify.get("suite") else []),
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
            *reviewed(review, repaired, seen, after),
            "",
            *(["## Proposed lessons", "", *lessons(learned), ""] if review.get("verdict") == "reject" else []),
            f"Agents wrote this and no person has read it yet. Cost: {money(run)}. [Run]({run_url})",
        ]
    )


def comment(first: str, detail: str, run: dict[str, Any], run_url: str, stopped: bool = False) -> str:
    mark = f"{MARK}{STOPPED}" if stopped else MARK
    return f"{mark}\n{first}\n\n{detail}\n\nCost: {money(run)}. [Run]({run_url})"


def said_before(body: str) -> str:
    """The words of such a comment, without its marks and its last line."""
    return body.replace("\r", "").replace(MARK, "").replace(STOPPED, "").rpartition("\n\nCost: ")[0].strip()
