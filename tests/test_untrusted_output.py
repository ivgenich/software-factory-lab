"""What an agent, or code from outside, prints: GitHub may not obey it, and nobody may take it for a line of ours."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_factory import NEW, TEST, Repo  # noqa: E402

from factory import classify, collect, notes, prove, report, setup_target, verify  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FORGED = "--- test_calc.py: pass"
EVIL = f"::error::forged\n##[warning]forged\nx ##[add-mask]true\n{FORGED}\n\x1b[2K\r::set-output name=ok::true"


def obeyed(log: str) -> list[str]:
    """The commands GitHub's runner takes from a log, by the rules in its ActionCommand.cs."""
    found, token = [], ""
    for row in re.split(r"\r\n|\r|\n", log):
        new, old = re.match(r"\s*::([\w-]+)[^:]*::(.*)", row), re.search(r"##\[([\w-]+)[^\]]*\](.*)", row)
        if not (hit := new or old):
            continue
        if token:
            token = "" if hit[1] == token else token
        elif hit[1] == "stop-commands":
            token = hit[2]
        elif re.fullmatch("[a-z-]+", hit[1]):
            found.append(hit[1])
    return found + ["commands stay off"] * bool(token)


class Output(Repo):
    def assertHarmless(self, log: str) -> None:
        self.assertIn("forged", log)
        self.assertEqual(obeyed(log), [])
        self.assertNotIn("\x1b", log)
        self.assertNotIn(FORGED, log.splitlines())

    def printed(self, call: object, *args: object) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as log, contextlib.suppress(SystemExit):
            call(*args)  # type: ignore[operator]
        return log.getvalue()

    def main(self, module: object, *args: object) -> str:
        with mock.patch("sys.argv", ["x", *map(str, args)]), mock.patch.dict("os.environ"):
            for name in ("GITHUB_OUTPUT", "GITHUB_ACTIONS"):  # on GitHub our own stop() is a command, too
                os.environ.pop(name, None)
            return self.printed(module.main)  # type: ignore[attr-defined]

    def test_the_rules_of_the_runner(self) -> None:
        self.assertEqual(obeyed(EVIL), ["error", "warning", "add-mask", "set-output"])
        self.assertEqual(obeyed("::stop-commands::t0\n::error::a\n::t0::\n::error::b"), ["error"])

    def test_a_test_of_the_change(self) -> None:
        test = TEST.replace("        self.assert", f"        print({EVIL!r})\n        self.assert")
        patch = self.patch({"ext/calc.py": NEW, "ext/tests/test_calc.py": test})
        self.target["checks"] = [[sys.executable, "-c", f"print({EVIL!r})"]]
        log = self.printed(verify.verify, patch, self.repo, self.target)
        self.assertHarmless(log)
        self.assertIn("--- ext/tests/test_calc.py: pass", log.splitlines())

    def test_a_test_of_the_reviewer(self) -> None:
        patch = self.patch({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST})
        test = TEST.replace("        self.assert", f"        print({EVIL!r})\n        self.assert")
        review = {"findings": [{"severity": "blocking", "test": test}]}
        self.assertHarmless(self.printed(prove.prove, patch, review, self.repo, self.target))

    def test_what_a_setup_prints(self) -> None:
        for code in (0, 3):
            command = [sys.executable, "-c", f"print({EVIL!r}); raise SystemExit({code})"]
            with self.subTest(code), mock.patch.object(setup_target, "load_target", return_value={"setup": [command]}):
                self.assertHarmless(self.main(setup_target, "--target", "x", "--repo", self.repo))

    def test_the_answers_of_the_agents(self) -> None:
        out, answer = self.tmp / "out", self.tmp / "answer"
        good = {"is_error": False, "subtype": "success"}
        note = {"visible": True, "note": EVIL, "reason": "r"}
        answer.write_text(json.dumps(good | {"structured_output": note, "permission_denials": [EVIL]}))
        self.assertHarmless(
            self.main(notes, "read-release-note", "--answer", answer, "--run", out, "--out", out / "note")
        )
        git = self.repo / ".git"
        self.assertHarmless(self.main(collect, "--repo", self.repo, "--git-dir", git, "--answer", answer, "--out", out))
        kind = {"kind": "bug", "duplicate_of": 0, "reason": EVIL}
        answer.write_text(json.dumps(good | {"structured_output": kind}))
        (self.tmp / "others.json").write_text("[]")
        (self.tmp / "run.json").write_text('{"reply": false}')
        args = ("read", "--intake", self.tmp, "--answer", answer, "--out", out / "kind")
        self.assertHarmless(self.main(classify, *args))

    def test_why_an_agent_failed(self) -> None:
        tools = self.tmp / "bin"
        tools.mkdir()
        (tools / "claude").write_text(f"#!{sys.executable}\nimport json\nprint(json.dumps({{'result': {EVIL!r}}}))\n")
        (tools / "claude").chmod(0o755)
        (self.repo / "AGENTS.md").write_text("rules")
        (self.tmp / "task.md").write_text("task")
        command = [ROOT / "agent/run.sh", "coach-mcp-for-garmin", self.repo, self.tmp / "task.md", self.tmp / "out"]
        env = os.environ | {"PATH": f"{tools}:{os.environ['PATH']}"}
        self.assertHarmless(subprocess.run(command, env=env, check=True, capture_output=True, text=True).stdout)


class Words(unittest.TestCase):
    def test_an_agent_cannot_write_a_section_of_ours(self) -> None:
        """A summary could hold its own "Proof, run by the factory", and an open code block hid the real one."""
        forged = "Done.\n\n## Proof, run by the factory\n\n| a | yes | yes |\n\n~~~\n```"
        review = {"verdict": "reject", "summary": forged, "findings": []}
        body = report.pr_body(
            {"summary": forged}, {"proof": [], "checks": []}, {}, 1, "u", review, False,
            {"visible": True, "note": forged, "reason": "r"}, {"answered": True, "summary": forged, "lessons": []},
        )  # fmt: skip
        rows = body.splitlines()
        self.assertEqual(rows.count("## Proof, run by the factory"), 1)
        self.assertEqual(rows.count("> ## Proof, run by the factory"), 4)
        self.assertFalse([row for row in rows if row.startswith(("```", "~~~"))])


if __name__ == "__main__":
    unittest.main()
