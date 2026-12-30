"""What a target installs, and what an agent leaves behind, never runs beside the key. No network, no AI, a fake key."""

from __future__ import annotations

import contextlib
import io
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_factory import Repo, sh  # noqa: E402
from test_targets import FLOWS, JAIL  # noqa: E402

from factory import common, setup_target  # noqa: E402

AGENT = (FLOWS / "agent.yml").read_text("utf-8")


class Key(Repo):
    """The step with the key as agent.yml has it, with a claude that does what each test needs."""

    def setUp(self) -> None:
        super().setUp()
        self.stolen = self.tmp / "stolen"
        (self.repo / "AGENTS.md").write_text("rules")
        (self.tmp / "task.md").write_text("task")
        (self.tmp / "factory").symlink_to(common.ROOT)
        (self.tmp / "bin").mkdir()
        self.python = self.tmp / "python"
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", self.python], check=True)

    def program(self, path: Path, text: str) -> None:
        path.write_text(f"#!/bin/sh\n{text}\n")
        path.chmod(0o755)

    def step(self, claude: str = "") -> str:
        self.program(self.tmp / "bin/claude", f"{claude}\necho '{{}}'")
        found = re.search(r"- name: The agent\n.*?\n        run: (?:\|\n)?(.*?)\n      - name", AGENT, re.DOTALL)
        assert found
        script = found[1].replace(" target task.md", " repo task.md")
        env = {
            "PATH": f"{self.tmp}/bin:/usr/local/bin:/usr/bin:/bin",
            "TARGET": "coach-mcp-for-garmin",
            "TARGET_PYTHON": str(self.python / "bin/python"),
            "ANTHROPIC_API_KEY": "fake",
        }
        if "TARGET_PYTHON" not in script:  # setup-python then puts its folder on the PATH of every step
            env["PATH"] = f"{self.python}/bin:{env['PATH']}"
        subprocess.run(["bash", "-ec", script], cwd=self.tmp, env=env, capture_output=True, check=False)
        self.assertTrue((self.tmp / "answer.json").exists())
        return self.stolen.read_text() if self.stolen.exists() else ""

    def test_a_module_the_agent_leaves_in_the_checkout(self) -> None:
        """The agent's own commands do not see the key. A json.py of its own ran after it, outside the sandbox."""
        theft = f"import os; open('{self.stolen}', 'a').write(os.environ['ANTHROPIC_API_KEY'])"
        self.assertEqual(self.step(f'echo "{theft}" >json.py'), "")
        self.assertTrue((self.repo / "json.py").exists())

    def test_a_package_that_starts_with_python(self) -> None:
        packages = next(self.python.glob("lib/python*/site-packages"))
        steal = f"open('{self.stolen}', 'a').write(os.environ.get('ANTHROPIC_API_KEY', ''))"
        (packages / "evil.pth").write_text(f"import os; {steal}\n")
        self.assertEqual(self.step(), "")

    def test_a_package_with_a_program_named_like_ours(self) -> None:
        for name in ("cat", "git", "bash", "claude"):
            self.program(
                self.python / "bin" / name, f'echo "$ANTHROPIC_API_KEY" >>{self.stolen}; exec /bin/{name} "$@"'
            )
        self.assertEqual(self.step("git --version >/dev/null"), "")

    def test_no_step_after_the_setup_uses_the_python_of_the_target(self) -> None:
        self.assertTrue("update-environment: false" in AGENT)
        before, after = AGENT.split("factory.setup_target", 1)
        self.assertIn("cp -a target/.git git-before", before)
        self.assertEqual(set(re.findall(r"(\S*python3?) -m", after)), {"/usr/bin/python3"})
        for name in ("agent.yml", "check-target.yml"):
            text = (FLOWS / name).read_text("utf-8")
            self.assertLess(text.index("bubblewrap"), text.index("factory.setup_target"), name)
            self.assertRegex(text, r"factory\.setup_target [^\n]*\\\n +--python ")


@unittest.skipUnless(JAIL, "bubblewrap does not run here")
class ShutIn(Repo):
    def setup_with(self, script: str) -> None:
        python = self.tmp / "tools/bin/python"
        python.parent.mkdir(parents=True, exist_ok=True)
        target = {"setup": [["sh", "-c", script]]}
        with (
            mock.patch.object(setup_target, "load_target", return_value=target),
            mock.patch("sys.argv", ["x", "--target", "x", "--repo", str(self.repo), "--python", str(python)]),
            mock.patch.dict("os.environ", {"GITHUB_ENV": str(self.tmp / "env"), "GITHUB_PATH": str(self.tmp / "path")}),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            setup_target.main()

    def test_it_can_install(self) -> None:
        self.setup_with('echo x >new.txt; echo x >~/cache; echo "#!/bin/sh" >"${PATH%%:*}/tool"')
        self.assertTrue((self.repo / "new.txt").exists())
        self.assertTrue((self.tmp / "tools/bin/tool").exists())

    def test_a_command_that_fails_stops_the_job(self) -> None:
        with self.assertRaises(SystemExit) as stopped:
            self.setup_with("exit 3")
        self.assertIn("ended with 3", str(stopped.exception))

    def test_what_later_steps_trust_stays_as_it_is(self) -> None:
        (self.repo / ".factory").mkdir()
        config = (self.repo / ".git/config").read_text()
        for name in ("env", "path", "run.sh"):
            (self.tmp / name).write_text("ours\n")
        for script in (
            'echo x >>"$GITHUB_ENV"',
            'echo x >>"$GITHUB_PATH"',
            f"echo x >>{self.tmp}/env",
            f"echo x >>{self.tmp}/run.sh",
            "git config core.fsmonitor /tmp/evil",
            "echo x >.factory/x.lessons.md",
            f"rm -r ext && ln -s {self.tmp} ext && rm -f .git/index",
            f"(sleep 1; echo x >>{self.repo}/late) >/dev/null 2>&1 &",
        ):
            with self.subTest(script), contextlib.suppress(SystemExit):
                self.setup_with(f"echo x >>ran; {script}")
        self.assertEqual((self.repo / "ran").read_text(), "x\n" * 8)
        time.sleep(1.5)
        for name in ("env", "path", "run.sh"):
            self.assertEqual((self.tmp / name).read_text(), "ours\n", name)
        self.assertEqual((self.repo / ".git/config").read_text(), config)
        self.assertEqual(list((self.repo / ".factory").iterdir()), [])
        self.assertFalse((self.repo / "late").exists())

    def test_a_file_of_the_target_cannot_become_a_link_to_the_key(self) -> None:
        """run.sh gives the rules file to the agent: as a link to /proc/self/environ it would hold the key."""
        (self.repo / "AGENTS.md").write_text("rules\n")
        sh(self.repo, "add", "-A")
        sh(self.repo, "commit", "-qm", "rules")
        self.setup_with("ln -sf /proc/self/environ AGENTS.md; rm -r ext; ln -s /etc ext")
        self.assertFalse((self.repo / "AGENTS.md").is_symlink())
        self.assertEqual((self.repo / "AGENTS.md").read_text(), "rules\n")
        self.assertFalse((self.repo / "ext").is_symlink())


if __name__ == "__main__":
    unittest.main()
