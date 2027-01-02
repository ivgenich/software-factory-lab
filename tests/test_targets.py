"""Every target's settings, the names other files repeat, the calls to GitHub, and the jail. No network and no AI."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_factory import NEW, TEST, Repo, sh  # noqa: E402

from factory import check_target, collect, common, gate, setup_target, verify  # noqa: E402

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
        good = common.load_target("coach-mcp-for-garmin")
        for change, word in (
            ({"max_files": None}, "max_files"),
            ({"repo": "x"}, "OWNER/NAME"),
            ({"base_branch_pattern": "("}, "regular expression"),
            ({"python": "3.9"}, "3.12"),
            ({"checks": ["ruff check"]}, "list of words"),
            ({"test_paths": []}, "test_paths"),
            ({"test_command": ["pytest"]}, "{name}"),
            ({"test_command": ["python", "-m", "pytest", "{name}"]}, "`test_format` has to be pytest"),
            ({"test_command": ["node_modules/.bin/vitest", "run", "{name}"]}, "`test_format` has to be vitest"),
            ({"test_format": "mocha", "test_cwd": None}, "it has to be unittest or pytest or jest or vitest"),
            ({"triage_setup": "no"}, "`triage_setup` has to be true or false"),
            ({"suite_minutes": 16}, "suite_minutes"),
            ({"suite_minuts": 5}, "`suite_minuts` is no setting, did you mean `suite_minutes`?"),
            ({"colour": "red"}, "`colour` is no setting"),
            ({"code_suffixes": ".json"}, "list of endings"),
            ({"suite_minutes": True}, "suite_minutes"),
        ):
            with self.subTest(word):
                self.assertIn(word, " ".join(common.wrong_settings(good | change)))

    def test_a_misspelled_name_is_one_mistake_with_its_right_name(self) -> None:
        target = common.load_target("coach-mcp-for-garmin")
        target["max_file"] = target.pop("max_files")
        found = common.wrong_settings(target)
        self.assertEqual(found[0], "`max_file` is no setting, did you mean `max_files`?")
        self.assertEqual(len(found), 2, found)

    def test_settings_that_are_no_settings_stop_with_a_reason(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict("os.environ", {"TARGET_DIR": folder}):
            for text, why in (('{"repo": "a/b",}', "x.json cannot be read as JSON: .*line 1"), ("[]", "one object")):
                (Path(folder) / "x.json").write_text(text)
                with self.subTest(text), self.assertRaisesRegex(SystemExit, why):
                    common.load_target("x")

    def test_the_template_protects_what_decides_how_tests_run(self) -> None:
        template = json.loads((common.ROOT / "docs/target-template.json").read_text())["forbidden_paths"]
        for name in (
            "package.json package-lock.json pnpm-lock.yaml yarn.lock jest.config.ts vitest.config.mts "
            "tsconfig.build.json conftest.py pytest.ini tox.ini setup.cfg .npmrc"
        ).split():
            for path in (name, f"services/one/{name}"):
                with self.subTest(path):
                    self.assertTrue(gate.matches(path, template))
        self.assertFalse(gate.matches("src/package.py", template))

    def test_a_fork_never_falls_back_to_our_target(self) -> None:
        ours = "github.repository == 'ivgenich/software-factory-lab' && 'coach-mcp-for-garmin' || 'no-target-given'"
        for name, times in (("factory.yml", 4), ("check-target.yml", 2), ("watch.yml", 1), ("learn.yml", 2)):
            text = (FLOWS / name).read_text()
            with self.subTest(name):
                self.assertEqual(text.count(f"vars.FACTORY_TARGET || ({ours})"), times)
                self.assertEqual(text.count("coach-mcp-for-garmin"), times)
        with self.assertRaisesRegex(SystemExit, "no-target-given.json does not exist"):
            common.load_target("no-target-given")

    def test_numbers_from_the_form_reach_the_line_as_numbers(self) -> None:
        # The form gives text. GitHub then never starts the called workflow, and says nothing.
        for name in (FLOWS / "factory.yml", common.ROOT / "docs/install.md"):
            for key in ("issue", "budget_usd"):
                with self.subTest(f"{name.name} {key}"):
                    self.assertIn(f"      {key}: ${{{{ fromJSON(inputs.{key}) }}}}", name.read_text())

    def test_one_version_of_claude_code(self) -> None:
        found = {v for p in FLOWS.glob("*.yml") for v in re.findall(r'CLAUDE_CODE_VERSION: "(.+)"', p.read_text())}
        self.assertEqual(len(found), 1, found)


class Environment(Repo):
    """The target's own code sees what it sees in its own workflows, and none of our variables."""

    names = (*common.OURS, *common.STEP_FILES)

    def test_a_command_of_the_target_does_not_see_our_variables(self) -> None:
        ours = {name: "0" for name in self.names} | {"GITHUB_ACTIONS": "true"}
        with mock.patch.dict("os.environ", ours):
            passed, said = verify.run(["env"], self.repo)
        seen = {row.partition("=")[0] for row in said.splitlines()}
        self.assertTrue(passed)
        self.assertEqual(seen & set(self.names), set())
        self.assertLessEqual({"PATH", "GITHUB_ACTIONS"}, seen)

    def test_setup_does_not_either(self) -> None:
        found = self.tmp / "found"
        for more, hidden in ((["--python", sys.executable], self.names), ([], common.OURS)):
            argv = ["x", "--target", "x", "--repo", str(self.repo), *more]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(setup_target, "shut_in", side_effect=lambda command, *_: command),
                mock.patch.object(setup_target, "load_target", return_value={"setup": [["sh", "-c", f"env >{found}"]]}),
                mock.patch.dict("os.environ", {name: str(self.tmp / "step") for name in self.names}),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                setup_target.main()
            seen = {row.partition("=")[0] for row in found.read_text().splitlines()}
            self.assertEqual(seen & set(hidden), set())

    def test_the_agent_hides_the_same_names(self) -> None:
        text = (common.ROOT / "agent/run.sh").read_text()
        listed = re.findall(r"for name in ([A-Z_\s\\]+); do", text)
        self.assertEqual(set(listed[0].replace("\\", " ").split()), set(self.names))
        self.assertIn('\nenv "${hide[@]}" claude ', text)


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

    def ready(self) -> None:
        for name, text in {"AGENTS.md": "x", "ext/calc.py": NEW, "ext/tests/test_calc.py": TEST}.items():
            (self.repo / name).write_text(text)
        sh(self.repo, "add", ".")

    def test_a_missing_command_or_file_is_named_and_nothing_runs(self) -> None:
        self.ready()
        with mock.patch.object(verify, "run", side_effect=AssertionError("something ran")):
            for key, value in (("checks", [["no-such"]]), ("test_build", [["no-such"]]), ("test_command", ["no-such"])):
                with self.subTest(key):
                    self.assertIn(f"`{key}`: no-such is not installed", self.found(**{key: value}))
            with mock.patch.object(check_target.shutil, "which", return_value="/x"):
                said = self.found(checks=[["npx", "tsc", "-p", "tsconfig.ci.json"]])
                self.assertIn("needs tsconfig.ci.json, which is not there", said)
            jest = {"test_format": "jest", "test_paths": ["ext/tests/test_*.py"]}
            self.assertIn("no package.json above ext/tests/test_calc.py", self.found(**jest))

    def test_output_nobody_can_read_is_not_ready(self) -> None:
        self.ready()
        self.assertIn("does not print what unittest prints", self.found(test_command=["true", "{name}"]))

    def main(self, module: object, *argv: str, **more: object) -> tuple[str, str]:
        """What the script printed, and the reason a later job gets."""
        out, given = io.StringIO(), self.tmp / "given"
        given.write_text("")
        env = {"FACTORY_JAIL": "0", "GITHUB_ACTIONS": "true", "GITHUB_OUTPUT": str(given)}
        with (
            mock.patch.object(sys, "argv", ["x", *argv, "--target", "x", "--repo", str(self.repo)]),
            mock.patch.object(module, "load_target", return_value=self.target | more),
            mock.patch.dict("os.environ", env),
            contextlib.redirect_stdout(out),
            contextlib.suppress(SystemExit),
        ):
            module.main()
        return out.getvalue(), given.read_text()

    def test_what_the_page_says(self) -> None:
        self.ready()
        (self.repo / "conftest.py").write_text("")
        sh(self.repo, "add", ".")
        said, given = self.main(check_target, "run")
        self.assertIn("::notice::The target is ready for a dry run, which ends at the preview.", said)
        self.assertRegex(said, "::warning::.*: conftest.py. Add them to `forbidden_paths`")
        self.assertEqual(given, "")
        for more in ({"forbidden_paths": ["AGENTS.md", "conftest.py"]}, {"allowed_exceptions": ["conftest.py"]}):
            self.assertNotIn("::warning::", self.main(check_target, "run", **more)[0])
        said, given = self.main(check_target, "run", checks=[["false"]])
        self.assertNotIn("::notice::", said)
        self.assertRegex(given, r"^why=The target is not ready, not even for a dry run: `checks`: false fails .*\n$")

    def test_a_run_that_has_begun_checks_its_own_commit(self) -> None:
        with mock.patch.object(check_target, "GitHub", side_effect=AssertionError("asked GitHub")):
            self.assertIn("base=abc\n", self.main(check_target, "base", "--sha", "abc")[1])

    def test_a_setup_that_fails_says_which_command(self) -> None:
        for command, word in (
            (["false"], "`false` failed: it ended with 1"),
            (["no-such"], "no-such is not installed"),
            (["npm", "ci"], "there is no package-lock.json"),
        ):
            with self.subTest(word):
                self.assertIn(word, self.main(setup_target, setup=[["true"], command])[1])
        self.assertEqual(self.main(setup_target, setup=[["true"]])[1], "")

    def test_only_a_file_that_is_surely_missing_is_named(self) -> None:
        (self.repo / "npm-shrinkwrap.json").write_text("{}")
        for command in (
            ["npm", "ci"],
            ["pnpm", "-C", "x", "install", "--frozen-lockfile"],
            ["tsc", "a.ts"],
            ["npm", "i"],
        ):
            with self.subTest(command):
                self.assertEqual(setup_target.lost_file(command, self.repo), "")


class Line(unittest.TestCase):
    """line.yml: a target that is not ready costs nothing."""

    def setUp(self) -> None:
        text = (FLOWS / "line.yml").read_text()
        self.jobs = dict(
            re.findall(r"^  ([a-z-]+):\n((?:(?:    .*)?\n)+)", text.partition("\njobs:\n")[2], re.MULTILINE)
        )

    def needs(self, job: str) -> list[str]:
        return re.findall(r"[\w-]+", re.findall(r"^    needs: (.+)$", self.jobs[job], re.MULTILINE)[0])

    def test_every_job_with_a_secret_needs_the_check(self) -> None:
        paid = [name for name, text in self.jobs.items() if "secrets" in text or "agent.yml" in text]
        self.assertEqual(paid, ["classify", "triage", "build", "review", "repair", "release-note", "lessons"])
        for name in paid:
            with self.subTest(name):
                self.assertIn("check", self.needs(name))
                condition = re.findall(r"^    if: (.+)$", self.jobs[name], re.MULTILINE)
                # Without an `if`, a job runs only when all it needs passed. !cancelled() takes that away.
                self.assertTrue(not condition or "&& needs.check.result == 'success' &&" in condition[0], condition)
                self.assertNotIn("||", condition[0].partition("needs.check.result")[0] if condition else "")

    def test_the_coder_waits_for_the_classifier_and_triage_which_start_together(self) -> None:
        self.assertEqual(self.needs("classify"), self.needs("triage"))
        self.assertLessEqual({"classify", "triage"}, set(self.needs("build")))
        self.assertIn("needs.classify.outputs.next != 'stop'", self.jobs["build"])

    def test_the_check_is_free_and_looks_at_the_commit_of_the_run(self) -> None:
        check = self.jobs["check"]
        self.assertEqual(self.needs("check"), ["intake"])
        self.assertIn("uses: ./.github/workflows/check-target.yml", check)
        self.assertIn("permissions:\n      contents: read\n    with:", check)
        self.assertIn(
            "own_settings: ${{ inputs.own_settings }}\n      sha: ${{ needs.intake.outputs.base_sha }}", check
        )
        flow = (FLOWS / "check-target.yml").read_text()
        self.assertNotIn("secrets", check + flow)
        self.assertIn(
            "SHA: ${{ inputs.sha }}\n        run: PYTHONPATH=factory python3 -m factory.check_target base", flow
        )
        self.assertIn('--sha "$SHA"', flow)

    def test_the_preview_says_why_and_offers_nothing_to_publish(self) -> None:
        preview = self.jobs["preview"]
        self.assertIn("check", self.needs("preview"))
        steps = preview.split("\n      - ")
        why = next(step for step in steps if step.startswith("name: Why no agent started"))
        self.assertIn("if: ${{ needs.check.result != 'success' }}", why)
        script = why.partition("run: |\n")[2]
        with tempfile.NamedTemporaryFile("r") as page:
            env = {"WHY": "50% `x` $(id)", "GITHUB_STEP_SUMMARY": page.name}
            subprocess.run(["bash", "-e", "-c", script], env=env, check=True)
            self.assertIn("# NOT_FINISHED: not started\n\n50% `x` $(id)\n\nNo agent ran", page.read())
        publish = next(step for step in steps if step.startswith("id: preview"))
        self.assertIn("if: ${{ needs.check.result == 'success' }}", publish)
        self.assertIn("needs.line.outputs.digest != ''", (FLOWS / "factory.yml").read_text())


class Collect(Repo):
    def collected(self, answer: dict) -> tuple[dict, str, str]:
        shutil.rmtree(self.tmp / "git", ignore_errors=True)  # its objects are read-only
        shutil.copytree(self.repo / ".git", self.tmp / "git")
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
        self.assertEqual(self.collected({})[1], "no_answer")  # its time was up: no error of its own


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
            mock.patch.object(verify, "layer", return_value=None),
            mock.patch("factory.verify.subprocess.run", full),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            verify.run(["true"], self.repo)

    def test_the_proof_works_inside(self) -> None:
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}):
            self.assertTrue(self.verified({"ext/calc.py": NEW, "ext/tests/test_calc.py": TEST})["ok"])

    def test_who_a_command_is(self) -> None:
        """The user of this job, without a capability, also when a layer was mounted first."""
        script = "id -u; grep -E '^Cap(Prm|Eff|Bnd|Amb)' /proc/self/status; umount . 2>/dev/null && echo unmounted"
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}):
            _, said = verify.run(["sh", "-c", script], self.repo)
        user, *rows = said.splitlines()
        self.assertEqual(user, str(os.getuid()))
        self.assertEqual({row.split()[1] for row in rows}, {"0" * 16})
        self.assertEqual(len(rows), 4)


class FullCopyJail(Jail):
    """The same without layers: some machines cannot mount one."""

    def setUp(self) -> None:
        super().setUp()
        off = mock.patch.object(verify, "layer", return_value=None)
        off.start()
        self.addCleanup(off.stop)


@unittest.skipUnless(JAIL, "bubblewrap does not run here")
class Layer(Repo):
    def setUp(self) -> None:
        super().setUp()
        jail = mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"})
        jail.start()
        self.addCleanup(jail.stop)
        with verify.copied(self.repo) as copy:
            if not copy.layer:
                self.assertNotIn("GITHUB_ACTIONS", os.environ, "no layer on GitHub: every run would copy again")
                self.skipTest("no layer can be mounted here")

    def tree(self) -> dict[str, tuple[int, int, bytes]]:
        files = [path for path in self.repo.rglob("*") if path.is_file()]
        return {str(p): (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes()) for p in files}

    def test_commands_share_a_layer_and_the_checkout_stays(self) -> None:
        before = self.tree()
        script = "echo x >ext/calc.py; rm -r ext/tests; chmod 777 ext; mkdir new; echo made >new/a"
        with verify.copied(self.repo) as copy:
            self.assertTrue(verify.run(["sh", "-c", script], self.repo, copy=copy)[0])
            look = "cat ext/calc.py new/a; ls ext/tests"
            self.assertIn("x\nmade\n", verify.run(["sh", "-c", look], self.repo, copy=copy)[1])
            self.assertFalse(verify.run(["ls", "ext/tests"], self.repo, copy=copy)[0])
            scratch = copy.files.parent
        self.assertEqual(self.tree(), before)
        self.assertFalse(scratch.exists())
        self.assertTrue(verify.run(["ls", "ext/tests"], self.repo)[0])  # the next layer starts from the checkout

    def test_a_stopped_command_leaves_a_layer_that_works(self) -> None:
        with verify.copied(self.repo) as copy:
            for _ in range(3):
                passed, said = verify.run(["sh", "-c", "sleep 60 & sleep 60"], self.repo, 0.3, copy)
                self.assertEqual((passed, said), (False, "stopped after 0 seconds"))
                self.assertTrue(verify.run(["sh", "-c", "rm -rf ext; mkdir ext"], self.repo, copy=copy)[0])
        self.assertFalse(copy.files.parent.exists())

    def test_the_marks_of_a_layer_cannot_be_forged(self) -> None:
        """Overlayfs keeps its notes in attributes of files. One that names another folder would open that folder."""
        code = "import os; os.mkdir('d'); os.setxattr('d', 'user.overlay.redirect', b'/ext'); print(os.listdir('d'))"
        with verify.copied(self.repo) as copy:
            _, said = verify.run([sys.executable, "-c", code], self.repo, copy=copy)
            self.assertNotIn("calc.py", said)
            self.assertEqual(verify.run(["ls", "-A", "d"], self.repo, copy=copy), (True, ""))

    def test_when_there_is_a_full_copy_instead(self) -> None:
        with verify.copied(self.repo, at_once=True) as copy:
            self.assertFalse(copy.layer)
            self.assertTrue((copy.files / "ext/calc.py").is_file())
        with mock.patch.object(verify, "LAYER", "exit 1"), verify.copied(self.repo) as copy:
            self.assertFalse(copy.layer)
            self.assertTrue(verify.run(["test", "-f", "ext/calc.py"], self.repo, copy=copy)[0])
        for name in ("a,b", "a:b", "a\\b"):
            (odd := self.tmp / name).mkdir()
            self.assertIsNone(verify.layer(odd, self.tmp))


if __name__ == "__main__":
    unittest.main()
