"""Every target's settings, the names other files repeat, the calls to GitHub, and the jail. No network and no AI."""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_factory import NEW, TEST, Repo, sh  # noqa: E402

from factory import check_target, collect, common, verify  # noqa: E402

FLOWS = common.ROOT / ".github/workflows"
TARGETS = sorted(p.stem for p in (common.ROOT / "targets").glob("*.json"))
JAIL = shutil.which("bwrap") and not subprocess.run(
    ["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"], capture_output=True, check=False
).returncode  # fmt: skip


class Settings(unittest.TestCase):
    def test_every_target_can_be_used(self) -> None:
        for name in TARGETS:
            with self.subTest(name):
                self.assertEqual(common.wrong_settings(common.load_target(name)), [])

    def test_the_template_has_every_setting(self) -> None:
        template = json.loads((common.ROOT / "docs/target-template.json").read_text())
        self.assertEqual(common.wrong_settings(template), [])
        self.assertEqual(set(template), set(common.SETTINGS))

    def test_mistakes_are_named_before_a_run_costs_money(self) -> None:
        good = common.load_target(TARGETS[0])
        for change, word in (
            ({"max_files": None}, "max_files"),
            ({"repo": "x"}, "OWNER/NAME"),
            ({"base_branch_pattern": "("}, "regular expression"),
            ({"python": "3.9"}, "3.12"),
            ({"checks": ["ruff check"]}, "list of words"),
            ({"test_paths": []}, "test_paths"),
            ({"test_command": ["pytest"]}, "{name}"),
        ):
            with self.subTest(word):
                self.assertIn(word, " ".join(common.wrong_settings(good | change)))

    def test_the_workflows_offer_every_target(self) -> None:
        for name in ("factory.yml", "try-notes.yml", "check-target.yml"):
            listed = re.findall(r"options: \[(.+)\]", (FLOWS / name).read_text())
            self.assertEqual(sorted(listed[0].split(", ")), TARGETS, name)

    def test_numbers_from_the_form_reach_the_line_as_numbers(self) -> None:
        # The form gives text. GitHub then never starts the called workflow, and says nothing.
        for name in (FLOWS / "factory.yml", common.ROOT / "README.md"):
            for key in ("issue", "budget_usd"):
                with self.subTest(f"{name.name} {key}"):
                    self.assertIn(f"      {key}: ${{{{ fromJSON(inputs.{key}) }}}}", name.read_text())

    def test_one_version_of_claude_code(self) -> None:
        found = {v for p in FLOWS.glob("*.yml") for v in re.findall(r'CLAUDE_CODE_VERSION: "(.+)"', p.read_text())}
        self.assertEqual(len(found), 1, found)


class Calls(unittest.TestCase):
    def ask(self, method: str, *answers: object) -> tuple[object, int]:
        rows = [a if isinstance(a, Exception) else contextlib.nullcontext(io.BytesIO(a)) for a in answers]
        with (
            mock.patch.object(common.time, "sleep"),
            mock.patch.object(common.urllib.request, "urlopen", side_effect=rows) as opened,
        ):
            try:
                got = common.GitHub("a/b", "t").call(method, "x")
            except common.GitHubError as error:
                got = error
        return got, opened.call_count

    def error(self, code: int, body: bytes = b"") -> urllib.error.HTTPError:
        return urllib.error.HTTPError("u", code, "m", None, io.BytesIO(body))

    def test_a_read_is_tried_again_and_a_write_is_not(self) -> None:
        self.assertEqual(self.ask("GET", self.error(502), TimeoutError(), b"[1]"), ([1], 3))
        got, times = self.ask("POST", self.error(502), b"[1]")
        self.assertEqual((got.code, times), (502, 1))
        self.assertEqual(self.ask("GET", self.error(404), b"[1]")[1], 1)

    def test_githubs_own_words_are_kept(self) -> None:
        body = json.dumps({"message": "Validation Failed", "errors": [{"message": "No commits\nbetween"}]}).encode()
        self.assertIn(
            "422 to POST x: Validation Failed No commits between", str(self.ask("POST", self.error(422, body))[0])
        )


class CheckTarget(Repo):
    def found(self, **more: object) -> str:
        with contextlib.redirect_stdout(io.StringIO()):
            return " ".join(check_target.failures(self.repo, self.target | more))

    def test_what_would_fail_on_every_change(self) -> None:
        (self.repo / "AGENTS.md").write_text("x")
        (self.repo / "ext/calc.py").write_text(NEW)
        (self.repo / "ext/tests/test_calc.py").write_text(TEST)
        sh(self.repo, "add", ".")
        self.assertEqual(self.found(), "")
        self.assertIn("RULES.md", self.found(rules_file="RULES.md"))
        self.assertIn("fits no file", self.found(test_paths=["none/*"]))
        self.assertIn("none of the first", self.found(test_command=["false", "{name}"]))
        self.assertIn("false fails", self.found(checks=[["false"]]))
        self.assertIn("no folder", self.found(test_cwd="nowhere"))


class Collect(Repo):
    def collected(self, answer: dict) -> tuple[dict, str, str]:
        shutil.copytree(self.repo / ".git", self.tmp / "git", dirs_exist_ok=True)
        (self.repo / "ext/calc.py").write_text(NEW)
        (self.tmp / "answer.json").write_text(json.dumps(answer))
        argv = ["x", "--repo", str(self.repo), "--git-dir", str(self.tmp / "git")]
        argv += ["--answer", str(self.tmp / "answer.json"), "--out", str(self.tmp / "out")]
        out = io.StringIO()
        with (
            mock.patch.object(sys, "argv", argv),
            mock.patch.dict("os.environ", {"GITHUB_OUTPUT": ""}),
            contextlib.redirect_stdout(out),
        ):
            collect.main()
        ended = json.loads((self.tmp / "out/cost.json").read_text())["ended"]
        result = json.loads((self.tmp / "out/result.json").read_text())
        return result, ended, out.getvalue() + (self.tmp / "out/change.patch").read_text()

    def test_a_change_called_done(self) -> None:
        done = {"subtype": "success", "is_error": False, "structured_output": {"status": "done"}}
        result, ended, text = self.collected(done)
        self.assertEqual((result, ended), ({"status": "done"}, "success"))
        self.assertIn("status=done\n", text)
        self.assertIn("+    return a + b", text)

    def test_an_agent_that_ran_out_of_money_is_not_done(self) -> None:
        result, ended, text = self.collected({"subtype": "error_max_budget_usd", "is_error": True})
        self.assertEqual((result, ended), ({}, "error_max_budget_usd"))
        self.assertIn("status=\n", text)


class NoJail(Repo):
    def test_a_jail_that_is_missing_or_not_chosen_stops_the_checks(self) -> None:
        with mock.patch.dict("os.environ"), contextlib.redirect_stdout(io.StringIO()):
            for value in (None, "", "true"):
                with self.subTest(value), self.assertRaises(SystemExit):
                    verify.os.environ.pop("FACTORY_JAIL", None)
                    if value is not None:
                        verify.os.environ["FACTORY_JAIL"] = value
                    verify.check_jail(self.repo)
            verify.os.environ["FACTORY_JAIL"] = "1"
            with mock.patch("factory.verify.run", return_value=(False, "no")), self.assertRaises(SystemExit):
                verify.check_jail(self.repo)


@unittest.skipUnless(JAIL, "bubblewrap does not run here")
class Jail(Repo):
    def test_a_test_cannot_reach_its_judge(self) -> None:
        outside, home = self.tmp / "answer", Path(common.__file__)
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}):
            for script in (f"echo '#' >>{home}", "echo x >.git/config", "ls /run/*"):
                with self.subTest(script):
                    self.assertFalse(verify.run(["sh", "-c", script], self.repo)[0])
            self.assertTrue(
                verify.run(
                    ["sh", "-c", "echo x >made && echo x >~/made && echo x >$0", str(outside)], self.repo / "ext"
                )[0]
            )
            self.assertIn("not installed", verify.run(["no-such-program"], self.repo)[1])
        self.assertFalse(outside.exists())

    def test_a_link_to_a_file_outside_is_not_written_through(self) -> None:
        """The first way out: mutate.py wrote its breaks to a file that a test had replaced by a link."""
        victim = self.tmp / "victim"
        victim.write_text("original")
        plant = f"        import os\n        os.unlink('calc.py')\n        os.symlink({str(victim)!r}, 'calc.py')\n"
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}):
            report = self.verified({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST + plant})
        self.assertGreater(report["strength"]["tried"], 0)
        self.assertEqual(victim.read_text(), "original")
        self.assertFalse((self.repo / "ext/calc.py").is_symlink())

    def test_a_folder_that_became_a_link_is_not_opened(self) -> None:
        """The second way out: the working folder of the next command, replaced by a link, became writable."""
        outside = self.tmp / "outside"
        outside.mkdir()
        swap = f"mv ../ext ../old && ln -s {outside} ../ext"
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}):
            for together in (True, False):
                with self.subTest(together=together), verify.copied(self.repo) as copy:
                    shared = copy if together else None
                    self.assertTrue(verify.run(["sh", "-c", swap], self.repo / "ext", copy=shared)[0])
                    done, _ = verify.run(["sh", "-c", "echo x >escaped"], self.repo / "ext", copy=shared)
                    self.assertEqual(done, not together)  # alone, it runs in a new copy and writes there
                    self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((self.repo / "ext").is_symlink())

    def test_nothing_a_command_writes_reaches_the_checkout(self) -> None:
        victim = self.tmp / "victim"
        victim.write_text("original")
        script = (
            f"echo x >calc.py; mkdir -p ../.github && echo x >../.github/a; echo x >{victim}; echo x >../.git/config"
        )
        config = (self.repo / ".git/config").read_text()
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}):
            verify.run(["sh", "-c", script], self.repo / "ext")
        self.assertEqual(sh(self.repo, "status", "--porcelain", "--ignored"), "")
        self.assertEqual((self.repo / ".git/config").read_text(), config)
        self.assertEqual(victim.read_text(), "original")

    def test_a_report_that_is_a_link_or_a_pipe_is_no_report(self) -> None:
        (self.tmp / "secret").write_text("{}")
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}), verify.copied(self.repo) as copy:
            script = f"echo '{{}}' >good; ln -s {self.tmp}/secret link; mkfifo pipe"
            verify.run(["sh", "-c", script], self.repo, copy=copy)
            self.assertEqual(verify.read_report("good", self.repo, copy), "{}\n")
            for name in ("link", "pipe", "missing"):
                with self.subTest(name), self.assertRaises(OSError):
                    verify.read_report(name, self.repo, copy)

    def test_no_copy_means_no_run(self) -> None:
        real = subprocess.run

        def full(command: list[str], **options: object) -> object:
            if command[0] == "cp":
                raise subprocess.CalledProcessError(1, command)
            return real(command, **options)

        with (
            mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}),
            mock.patch("factory.verify.subprocess.run", full),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            verify.run(["true"], self.repo)

    def test_the_proof_works_inside(self) -> None:
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}):
            self.assertTrue(self.verified({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST})["ok"])


if __name__ == "__main__":
    unittest.main()
