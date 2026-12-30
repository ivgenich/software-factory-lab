"""Write a target's settings: look at a checkout, and fill in how to install, test and check it. No AI and no cost.

    python -m factory.new_target --repo DIR [--slug OWNER/NAME] [--owner LOGIN] [--branch NAME] [--name N] [--inside]

It only reads files that git follows and runs nothing of the target. The settings go to targets/ here, or with --inside
to .factory/project.json in the target, which then runs the line in its own Actions. It guesses from the usual files:
lockfiles, pyproject.toml, package.json and what the target's own workflows run. It says what it could not tell.
Whether the guess works is for `Check target` to say.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any

import tomllib

from factory.common import ROOT, git, settings_dir, show, stop, visible, write_json, wrong_settings
from factory.gate import ALWAYS_FORBIDDEN, matches

TEMPLATE = ROOT / "docs/target-template.json"
GUIDE = ROOT / "docs/install.md"
MAX_FILE = 1_000_000  # bytes
PYTHONS = (13, 14, 12)  # in the order they are tried
NODE = 24
RULES = ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md", "CONTRIBUTING.md", ".github/CONTRIBUTING.md")
RULES += ("README.md", "README.rst")
SKIP = re.compile(r"(?:^|/)(?:node_modules|vendor|third_party|fixtures|examples?|templates?|docs?|docs_src|\.[^/]+)/")
BROWSER = re.compile(r"(?:^|/)(?:e2e|cypress|playwright|browser)/|\.e2e[-.]")
PY_TEST = re.compile(r"(?:^|/)(?:test_[^/]*|[^/]*_test)\.py$")
JS_TEST = re.compile(r"\.(?:test|spec)\.[cm]?[jt]sx?$|(?:^|/)__tests__/(?:[^/]+/)*[^/]+\.[cm]?[jt]sx?$")
PINNED = re.compile(  # more than the template has: what sets up the checks or builds the target
    r"(?:^|/)(?:mypy\.ini|\.?ruff\.toml|\.flake8|\.pre-commit-config\.yaml|noxfile\.py|Makefile|justfile|turbo\.json|nx\.json"
    r"|biome\.jsonc?|\.eslintrc[^/]*|eslint\.config\.[^/]+|\.prettierrc[^/]*|poetry\.lock|Pipfile(?:\.lock)?|setup\.py"
    r"|constraints[^/]*\.txt|bun\.lockb?|\.nvmrc|\.python-version|\.node-version)$"
)
DEV = ("test", "tests", "testing", "dev", "ci")
TOOLS = ("ruff", "black", "flake8", "isort", "mypy", "pyright")
HERE = (
    "at=$(python -c 'import sys; print(sys.prefix)')"  # the one folder besides the checkout that `setup` may write to
)


class Repo:
    """The files git follows in a checkout. A link is left out: it can lead anywhere."""

    def __init__(self, root: Path) -> None:
        self.root = root
        names = [name for name in git("ls-files", "-z", cwd=root).split("\0") if name]
        self.files = [name for name in names if (root / name).is_file() and not self.linked(name)]
        self.known = set(self.files)

    def linked(self, name: str) -> bool:
        path = self.root / name
        return any(p.is_symlink() for p in (path, *path.parents) if p != self.root and self.root in p.parents)

    def text(self, name: str) -> str:
        path = self.root / name
        if name not in self.known or path.stat().st_size > MAX_FILE:
            return ""
        return path.read_text("utf-8", "replace")

    def toml(self, name: str) -> dict[str, Any]:
        try:
            return tomllib.loads(self.text(name))
        except tomllib.TOMLDecodeError:
            return {}

    def package(self, folder: str) -> dict[str, Any]:
        try:
            found = json.loads(self.text(at(folder, "package.json")) or "{}")
        except ValueError:
            return {}
        return found if isinstance(found, dict) else {}


def at(folder: str, name: str) -> str:
    return name if folder == "." else f"{folder}/{name}"


def above(name: str) -> list[str]:
    """The folders a file is in, from its own to the top, which is "."."""
    return [str(p) for p in PurePosixPath(name).parents]


def table(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def common_home(repo: Repo, tests: list[str], marks: tuple[str, ...]) -> str:
    """The project most of the tests belong to: the nearest folder above each that has one of the files in MARKS."""
    inside = re.compile(r"(?:^|/)tests?(?:/|$)")  # a requirements.txt there is not another project

    def home(test: str) -> str:
        folders = [f for f in above(test) if not inside.search(f)]
        return next((f for f in folders if any(at(f, m) in repo.known for m in marks)), ".")

    homes = Counter(map(home, tests))
    return homes.most_common(1)[0][0]


# What the target's own workflows run


def ci_text(repo: Repo) -> str:
    return "\n".join(repo.text(n) for n in repo.files if re.fullmatch(r"\.github/workflows/[^/]+\.ya?ml", n))


def ci_checks(repo: Repo) -> list[list[str]]:
    """The linters and type checkers that the target's workflows or its pre-commit call, without what repairs files."""
    found: list[list[str]] = []
    for line in ci_text(repo).splitlines():
        line = re.sub(r"^\s*(?:-\s+)?(?:run:\s*)?", "", line).strip().strip("\"'")
        line = re.sub(r"^(?:uv run|poetry run|pipenv run|python3? -m)\s+", "", line)
        if not re.match(rf"(?:{'|'.join(TOOLS)})(?:\s|$)", line) or re.search(r"[$|&;<>`\\]|--version|--help", line):
            continue
        try:
            words = [word for word in shlex.split(line, comments=True) if word not in ("--fix", "--diff")]
        except ValueError:
            continue
        words = [word for word in words if not word.startswith("--output-format")]
        if (words[0] in ("black", "isort") or words[:2] == ["ruff", "format"]) and "--check" not in words:
            words.append("--check")
        found.append(words)
    hooks = repo.text(".pre-commit-config.yaml")
    if not any(words[0] == "ruff" for words in found):
        if re.search(r"id:\s*ruff(?:-check)?\s*$", hooks, re.M):
            found.append(["ruff", "check", "."])
        if re.search(r"id:\s*ruff-format\s*$", hooks, re.M):
            found.append(["ruff", "format", "--check", "."])
    return [words for i, words in enumerate(found) if words not in found[:i]]


def pinned(tool: str, repo: Repo) -> str:
    """TOOL with the version the target's workflows or its pre-commit name."""
    version = re.search(rf"\b{tool}==([\w.]+)", ci_text(repo))
    hooks = repo.text(".pre-commit-config.yaml")
    hook = re.search(rf"/{tool}(?:-pre-commit)?\s+rev:[^\n]*?\bv?(\d+\.[\d.]*\d)\b", hooks)  # also "SHA # frozen: v1.2"
    chosen = version or hook
    return f"{tool}=={chosen[1]}" if chosen else tool


# Python


def python_version(wanted: str) -> str | None:
    """A version the factory runs on and `requires-python` allows, or None."""
    rows = re.findall(r"(>=|<=|<|>|==|~=|!=|\^)?\s*3(?:\.(\d+))?(\.\d+|\.\*)?", wanted)

    def fits(minor: int) -> bool:
        for sign, text, patch in rows:
            if not text:
                continue
            limit = int(text)
            wrong = {
                "<": minor > limit or (minor == limit and patch in ("", ".0", ".*")),
                "<=": minor > limit,
                ">": minor < limit,
                "==": minor != limit,
                "!=": minor == limit and patch in ("", ".*"),
            }.get(sign, minor < limit)
            if wrong:
                return False
        return True

    return next((f"3.{minor}" for minor in PYTHONS if fits(minor)), None)


def uses_pytest(repo: Repo, home: str, tests: list[str]) -> bool:
    named = ("pyproject.toml", "setup.py", "setup.cfg", "tox.ini", "pytest.ini", "noxfile.py", "Pipfile")
    texts = [repo.text(at(home, name)) for name in named]
    texts += [repo.text(name) for name in requirements(repo, home)]
    if any("pytest" in text for text in texts) or any(PurePosixPath(n).name == "conftest.py" for n in repo.files):
        return True
    return any(re.search(r"^(?:import pytest|from pytest|(?:async )?def test_)", repo.text(t), re.M) for t in tests)


def requirements(repo: Repo, home: str) -> list[str]:
    words = "|".join(DEV)
    name = re.compile(
        rf"requirements\.txt|requirements[-_.](?:{words})\.txt|(?:{words})[-_.]requirements\.txt|(?:requirements/(?:{words})|tests?/requirements)\.txt"
    )
    inside = [n for n in repo.files if home == "." or n.startswith(f"{home}/")]
    called = re.findall(r"(?:-r|--requirement)[ =]?([\w./-]+\.txt)", ci_text(repo)) if home == "." else []
    named = {n.removeprefix("./") for n in called if not re.search(r"docs?\b|lint|release|publish", n)}
    return [n for n in inside if name.fullmatch(n if home == "." else n[len(home) + 1 :]) or n in named]


def python_setup(repo: Repo, home: str, extra: list[str]) -> list[list[str]]:
    """The commands that install the target and EXTRA into the Python that is there."""
    pip, project = ["python", "-m", "pip", "install", "--quiet"], repo.toml(at(home, "pyproject.toml"))
    extras = [n for n in DEV if n in table(table(project.get("project")).get("optional-dependencies"))]
    groups = [n for n in DEV if n in table(project.get("dependency-groups"))]
    if at(home, "uv.lock") in repo.known:
        words = [f"--{kind} {name}" for kind, names in (("extra", extras), ("group", groups)) for name in names]
        export = " ".join(["uv export --frozen --quiet --no-hashes", *words])
        folder = "" if home == "." else f"cd {shlex.quote(home)} && "
        # Not `uv sync`: that wants an environment of its own, and the later jobs run this Python.
        install = 'uv pip install --quiet --python "$(command -v python)" -r /tmp/needs.txt'
        line = f"{folder}{export} >/tmp/needs.txt && {install}"
        return [[*pip, "uv"], ["bash", "-c", line], [*pip, *extra]]
    if at(home, "poetry.lock") in repo.known:
        poetry = [] if home == "." else ["--directory", home]
        named = [n for n in DEV if n in table(table(table(project.get("tool")).get("poetry")).get("group"))]
        more = ["--with", ",".join(named)] if named else []
        more += [word for name in extras for word in ("--extras", name)]
        install = ["env", "POETRY_VIRTUALENVS_CREATE=false", "poetry", *poetry, "install", "--no-interaction", *more]
        return [[*pip, "poetry"], install, [*pip, *extra]]
    words = [word for name in requirements(repo, home) for word in ("-r", name)]
    hashed = [[*pip, *words]] if any("--hash=" in repo.text(name) for name in requirements(repo, home)) else []
    words = [] if hashed else words  # with one hash, pip wants a hash for everything in the same command
    if "build-system" in project or at(home, "setup.py") in repo.known:
        words += ["-e", (home if home == "." else f"./{home}") + (f"[{','.join(extras)}]" if extras else "")]
    elif isinstance(needs := table(project.get("project")).get("dependencies"), list):
        words += [need for need in needs if isinstance(need, str)]
    if groups:
        where = "" if home == "." else f"{home}/pyproject.toml:"
        words += [word for name in groups for word in ("--group", where + name)]
    first = [[*pip, "--upgrade", "pip"]] if groups else []  # an older pip does not know --group
    return [*first, *hashed, *([[*pip, *words, *extra]] if words or extra else [])]


def test_folder(name: str) -> str:
    """The top folder of tests a file is in, or its own folder."""
    parts = PurePosixPath(name).parts[:-1]
    ends = [i for i, part in enumerate(parts) if part.lower() in ("test", "tests")]
    return "/".join(parts[: ends[0] + 1] if ends else parts) or "."


def python_paths(tests: list[str]) -> list[str]:
    """The fewest patterns that fit the tests. `*` also stands for a "/"."""
    folders = Counter(map(test_folder, tests))
    found = set()
    for test in tests:
        name = "test_*.py" if PurePosixPath(test).name.startswith("test_") else "*_test.py"
        folder = "*" if len(folders) > 4 else test_folder(test)
        deeper = "" if len(folders) > 4 or str(PurePosixPath(test).parent) == folder else "*/"
        found.add(at(folder, deeper + name))
    return sorted(found)


def unittest_settings(repo: Repo, home: str, tests: list[str]) -> dict[str, Any]:
    """unittest gets one start folder, so the one with the most tests."""
    inside = [t if home == "." else t[len(home) + 1 :] for t in tests if home == "." or t.startswith(f"{home}/")]
    start = Counter(map(test_folder, inside)).most_common(1)[0][0]
    top = PurePosixPath(start)
    while str(top) != "." and at(home, at(str(top), "__init__.py")) in repo.known:
        top = top.parent
    command = ["python", "-B", "-m", "unittest", "discover", "-s", start, "-t", str(top), "-p", "{name}"]
    paths = [p for t in inside if test_folder(t) == start for p in python_paths([at(home, t)])]
    return {"test_command": command, "test_cwd": home, "test_paths": sorted(set(paths))}


def python_target(repo: Repo, tests: list[str], look: list[str]) -> dict[str, Any]:
    marks = ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "poetry.lock", "uv.lock")
    home = common_home(repo, tests, marks)
    tests = [t for t in tests if home in above(t)]
    project = repo.toml(at(home, "pyproject.toml"))
    poetry = table(table(table(project.get("tool")).get("poetry")).get("dependencies")).get("python", "")
    wanted = str(table(project.get("project")).get("requires-python") or poetry or "")
    if not (version := python_version(wanted)):
        stop(f"The target allows Python {visible(wanted)[:60]}, and the factory needs 3.12 to 3.14.")
    settings: dict[str, Any] = {"python": version}
    pytest = uses_pytest(repo, home, tests)
    if pytest:
        settings |= {
            "test_format": "pytest",
            "test_command": ["python", "-B", "-m", "pytest", "--junitxml={report}", "{path}"],
            "test_cwd": home,
            "test_paths": python_paths(tests),
            "review_test_name": "test_review_finding_{number}.py",
        }
    else:
        settings |= unittest_settings(repo, home, tests)
    checks = ci_checks(repo) if home == "." else []
    if home != "." and ci_checks(repo):
        look.append(
            f"Your workflows run linters. The tests are in `{home}`, so add those linters to `checks` yourself."
        )
    if not checks:
        code = [n for n in repo.files if n.endswith(".py") and not SKIP.search(n) and not PY_TEST.search(n)]
        code = [n for n in code if "tests" not in n.split("/") and "test" not in n.split("/")]
        tops = sorted({PurePosixPath(n).parts[0] for n in code} - {"docs", "doc"})
        checks = [["python", "-m", "compileall", "-q", *tops]] if tops else []
        look.append(
            "No linter was found in your workflows. `checks` only compiles the code: add what every change has to pass."
        )
    tools = [pinned(tool, repo) for tool in dict.fromkeys(words[0] for words in checks) if tool in TOOLS]
    setup = python_setup(repo, home, [*(["pytest"] if pytest else []), *tools])
    return settings | {"setup": setup, "checks": checks}


# Node.js


def runner_of(repo: Repo, folder: str) -> str:
    """Jest or Vitest, as the package.json in FOLDER or one above it says; empty when neither does."""
    for name in (folder, *above(folder)) if folder != "." else (".",):
        package = repo.package(name)
        needs = table(package.get("devDependencies")) | table(package.get("dependencies"))
        script = str(table(package.get("scripts")).get("test", ""))
        for runner in ("vitest", "jest"):
            if (
                runner in needs
                or re.search(rf"\b{runner}\b", script)
                or (runner == "jest" and "react-scripts" in needs)
            ):
                return runner
    return ""


def node_version(repo: Repo, home: str) -> str:
    for name in (".nvmrc", ".node-version"):
        if found := re.match(r"v?(\d+[\d.]*)\s*$", repo.text(at(home, name)) or repo.text(name)):
            return found[1]
    wanted = str(table(repo.package(home).get("engines")).get("node", ""))
    exact = re.fullmatch(r"\s*[~^]?v?(\d+)(?:\.[\dx*]+)*\s*", wanted)
    low = max((int(n) for n in re.findall(r"(?:>=|\^|~)\s*v?(\d+)", wanted)), default=0)
    return exact[1] if exact else str(max(NODE, low))


def node_setup(repo: Repo, home: str, look: list[str]) -> tuple[str, list[list[str]]]:
    """The package manager and what installs with it. It goes into Python's folder: `setup` may write there."""
    wanted = str(repo.package(home).get("packageManager") or "").strip()
    named = re.match(r"(npm|pnpm|yarn)@([\w.-]+)", wanted)
    if wanted and not re.match(r"(?:npm|pnpm|yarn)(?:@|$)", wanted):
        name = re.sub(r"[^\w@/.-]", "", wanted[:1] + wanted[1:].partition("@")[0])[:60]  # anyone can write there
        look.append(
            f"`{at(home, 'package.json')}` names the package manager `{name or '?'}`, which the factory does not know. "
            "`setup` may need a change."
        )
    inside, version = "" if home == "." else f"cd {shlex.quote(home)} && ", named[2] if named else ""
    quiet = 'npm install --global --no-fund --no-audit --prefix "$at"'
    # husky writes to .git, which is closed there. The variable does nothing where nobody reads it.
    if at(home, "pnpm-lock.yaml") in repo.known:
        tool = f"pnpm@{version or 10}"
        line = f'{HERE} && {quiet} {tool} && {inside}pnpm install --frozen-lockfile --store-dir "$at/pnpm-store"'
        return "pnpm", [["env", "HUSKY=0", "bash", "-c", line]]
    if at(home, "yarn.lock") in repo.known:
        if "# yarn lockfile v1" in repo.text(at(home, "yarn.lock")):
            return "yarn", [
                ["env", "HUSKY=0", "bash", "-c", f"{HERE} && {quiet} yarn@1 && {inside}yarn install --frozen-lockfile"]
            ]
        tool = f"@yarnpkg/cli-dist@{version or 4}"
        if "node-modules" not in repo.text(at(home, ".yarnrc.yml")):
            look.append("Yarn without `nodeLinker: node-modules` was not tried with the factory.")
        line = f"{HERE} && {quiet} {tool} && {inside}yarn install --immutable"
        return "yarn", [["env", "HUSKY=0", "YARN_ENABLE_GLOBAL_CACHE=false", "bash", "-c", line]]
    if any(at(home, name) in repo.known for name in ("bun.lock", "bun.lockb")):
        stop("The target installs with Bun, which the factory does not know. Write its settings by hand.")
    folder = [] if home == "." else ["--prefix", home]
    locked = any(at(home, name) in repo.known for name in ("package-lock.json", "npm-shrinkwrap.json"))
    if not locked:
        look.append("There is no lockfile, so two runs may install different versions.")
    install = ["ci"] if locked else ["install", "--no-package-lock"]
    return "npm", [["env", "HUSKY=0", "npm", *folder, *install, "--no-fund", "--no-audit"]]


def js_pattern(test: str, folder: str) -> str:
    if found := re.search(r"\.(?:test|spec)\.[cm]?[jt]sx?$", test):
        return at(folder, f"*{found[0]}")
    return at(folder, f"*__tests__/*{PurePosixPath(test).suffix}")


def js_paths(tests: list[str], others: list[str]) -> list[str]:
    """Patterns by top folder, or by the tests' own folders where a top folder also has tests of another kind."""
    found = {js_pattern(t, above(t)[-2] if len(above(t)) > 1 else ".") for t in tests}
    mixed = {pattern for pattern in found if any(matches(name, [pattern]) for name in others)}
    return sorted((found - mixed) | {js_pattern(t, above(t)[0]) for t in tests if matches(t, sorted(mixed))})


def node_target(repo: Repo, tests: list[str], look: list[str]) -> dict[str, Any]:
    homes = {t: next((f for f in above(t) if at(f, "package.json") in repo.known), ".") for t in tests}
    runners = {
        t: "" if BROWSER.search(t) or "@playwright/test" in repo.text(t) else runner_of(repo, homes[t]) for t in tests
    }
    count = Counter(name for name in runners.values() if name)
    if not count:
        stop("The JavaScript tests run with neither Jest nor Vitest, and the factory knows no other runner.")
    runner = count.most_common(1)[0][0]
    ours, others = [t for t in tests if runners[t] == runner], [t for t in tests if runners[t] != runner]
    if others:
        look.append(f"{len(others)} test files do not run with {runner} and are left out, for example `{others[0]}`.")
    locks = ("pnpm-lock.yaml", "yarn.lock", "package-lock.json", "npm-shrinkwrap.json", "bun.lock", "bun.lockb")
    home = common_home(repo, ours, locks)
    if at(home, "package.json") not in repo.known:
        home = homes[ours[0]]
    tool, setup = node_setup(repo, home, look)
    scripts = table(repo.package(home).get("scripts"))
    names = [n for n in ("typecheck", "type-check", "check-types", "tsc") if n in scripts][:1]
    if "lint" in scripts and "--fix" not in str(scripts["lint"]) and re.search(r"\blint\b", ci_text(repo)):
        names.append("lint")
    where = [] if home == "." else {"npm": ["--prefix", home], "pnpm": ["-C", home], "yarn": ["--cwd", home]}[tool]
    checks = [[tool, *where, "run", name] for name in names]
    if not checks and home == "." and "tsconfig.json" in repo.known:
        checks = [["npx", "tsc", "--noEmit"]]
    if not checks:
        look.append("No type check or linter was found. `checks` is empty: add what every change has to pass.")
    if "workspaces" in repo.package(home) or at(home, "pnpm-workspace.yaml") in repo.known:
        look.append(
            "This is a monorepo. If its tests read compiled packages, build them in `setup` and in `test_build`."
        )
    path = {"jest": ["--runTestsByPath", "{path}"], "vitest": ["{path}"]}[runner]
    command = {"jest": ["npx", "jest", "--json"], "vitest": ["npx", "vitest", "run", "--reporter=json"]}[runner]
    kind = Counter(re.search(r"(?:\.(?:test|spec))?\.[cm]?[jt]sx?$", t)[0] for t in ours).most_common(1)[0][0]
    return {
        "python": "3.13",
        "node": node_version(repo, home),
        "setup": setup,
        "test_format": runner,
        "test_command": [*command, "--outputFile={report}", *path],
        "test_paths": js_paths(ours, others),
        "review_test_name": f"review-finding-{{number}}{kind if '.t' in kind or '.s' in kind else '.test' + kind}",
        "code_suffixes": sorted(
            {PurePosixPath(n).suffix for n in repo.files if re.search(r"\.(?:[cm]?[jt]s|[jt]sx|vue|svelte)$", n)}
        ),
        "checks": checks,
    }


# Both


def protected(repo: Repo, known: list[str], rules: str) -> list[str]:
    """The template's list, and more files of this target that decide how it is checked or built."""
    more = [name for name in repo.files if PINNED.search(name) and not SKIP.search(name)] + [rules]
    return [*known, *sorted({name for name in more if not matches(name, [*ALWAYS_FORBIDDEN, *known])})]


def detect(repo: Repo, slug: str, owner: str, branch: str) -> tuple[dict[str, Any], list[str]]:
    """The settings, and what a person should look at."""
    look: list[str] = []
    template = json.loads(TEMPLATE.read_text("utf-8"))
    tests = [name for name in repo.files if not SKIP.search(name)]
    python, node = [t for t in tests if PY_TEST.search(t)], [t for t in tests if JS_TEST.search(t)]
    if not python and not node:
        stop("No tests were found: neither test_*.py nor *.test.ts or the like. The factory proves a fix with a test.")
    rules = next((name for name in RULES if name in repo.known), "")
    if not rules:
        stop("The target has no AGENTS.md, CLAUDE.md, CONTRIBUTING.md or README.md: write a short AGENTS.md first.")
    if rules != "AGENTS.md" and rules != "CLAUDE.md":
        look.append(f"There is no AGENTS.md. The agents get `{rules}` as the rules of the project.")
    if python and node:
        one, other = ("Python", "JavaScript") if len(python) >= len(node) else ("JavaScript", "Python")
        look.append(
            f"There are tests in Python and in JavaScript. These settings are for {one}: {other} is not proven."
        )
    found = python_target(repo, python, look) if len(python) >= len(node) else node_target(repo, node, look)
    if found.get("test_format") in ("jest", "vitest"):
        del template["test_cwd"]
    settings = template | {
        "repo": slug,
        "owner": owner,
        "rules_file": rules,
        "base_branch_pattern": f"^{re.escape(branch)}$",
        "forbidden_paths": protected(repo, template["forbidden_paths"], rules),
    }
    settings |= found
    if wrong := wrong_settings(settings):
        stop(f"The settings that were found cannot be used: {'; '.join(wrong)}.")
    return settings, look


def notes(settings: dict[str, Any]) -> str:
    """What the agents read about the target."""
    command = " ".join(settings["test_command"]).replace("--junitxml={report} ", "")
    command = command.replace("--json ", "").replace("--reporter=json ", "").replace("--outputFile={report} ", "")
    command = command.replace("{path}", "PATH").replace("{name}", "test_NAME.py")
    node = settings.get("test_format") in ("jest", "vitest")
    cwd = (
        "the package of the test"
        if node
        else "the top"
        if settings["test_cwd"] == "."
        else f"`{settings['test_cwd']}/`"
    )
    rows = [
        "# This repository",
        "",
        f"- Proof tests go where {', '.join(f'`{path}`' for path in settings['test_paths'])} fits. Run one from {cwd}:",
        f"  `{command}`.",
    ]
    if settings["checks"]:
        rows.append(f"- Then run {', '.join(f'`{shlex.join(words)}`' for words in settings['checks'])}.")
    rows += [
        "- What the tests need is installed. There is no network for them. A skipped test proves nothing: check that",
        "  your proof test really runs. Name what could not run under `not_checked`.",
        "- Do not edit lockfiles, or what builds the project or sets up its tests and checks.",
    ]
    return "\n".join(rows) + "\n"


def workflow(commit: str) -> str:
    """The workflow of a target that runs the line itself, as the guide has it."""
    found = re.search(r"```yaml\n(name: Software factory\n.*?)```", GUIDE.read_text("utf-8"), re.S)
    if not found:
        raise RuntimeError("the guide has no workflow for a target")
    return found[1].replace("@COMMIT", f"@{commit}")


def origin(root: Path) -> str:
    """OWNER/NAME from the address of `origin`, or an empty string."""
    try:
        address = git("remote", "get-url", "origin", cwd=root).strip()
    except RuntimeError:
        return ""
    return slug_of(address)


def slug_of(text: str) -> str:
    """OWNER/NAME from that or from an address on GitHub, or an empty string."""
    text = re.sub(r"^(?:https?://(?:[^/@]+@)?github\.com/|(?:ssh://)?git@github\.com[:/])", "", text.strip())
    found = re.fullmatch(r"([\w.-]+/[\w.-]+?)(?:\.git)?/?", text)
    return found[1] if found else ""


def first_branch(root: Path) -> str:
    """The branch GitHub shows first, as far as this checkout knows, or the one it is on."""
    try:
        return git("symbolic-ref", "--short", "refs/remotes/origin/HEAD", cwd=root).strip().partition("/")[2]
    except RuntimeError:
        return git("branch", "--show-current", cwd=root).strip()


def tell(settings: dict[str, Any], look: list[str], files: list[Path], name: str, inside: bool) -> str:
    """What was written and what comes next, for the screen and for the run's page."""
    rows = [f"Settings for {settings['repo']}, target name {name}", ""]
    rows += [f"- wrote {file}" for file in files]
    rows += ["", "Found:", f"- tests: {settings.get('test_format', 'unittest')}, {', '.join(settings['test_paths'])}"]
    rows += [f"- setup: {shlex.join(words)}" for words in settings["setup"]]
    rows += [f"- check: {shlex.join(words)}" for words in settings["checks"]]
    rows += ["", "Please look at:", *(f"- {text}" for text in look)] if look else []
    after = (
        "Merge these files, then start `Software factory`"
        if inside
        else f"Commit these files, start `Check target` with {name}"
    )
    return "\n".join([*rows, "", f"Next: {after}: a free check that names what does not work."])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--slug", default="", help="OWNER/NAME; without it, from the checkout's `origin`")
    parser.add_argument("--owner", default="", help="who approves and answers; without it, OWNER")
    parser.add_argument("--branch", default="", help="the branch a run starts from; without it, the default branch")
    parser.add_argument(
        "--name", default="", help="what to call the target; without it, NAME, or project with --inside"
    )
    parser.add_argument("--inside", action="store_true", help="write into the target, which then runs the line itself")
    args = parser.parse_args()
    root = args.repo.resolve()
    if not (root / ".git").exists():
        stop(f"{args.repo} is not the top of a git checkout.")
    slug = slug_of(args.slug) if args.slug else origin(root)
    if not slug:
        stop("Which repository is this? Give it as --slug OWNER/NAME.")
    name = (
        args.name
        or ("project" if args.inside else "")
        or re.sub(r"[^A-Za-z0-9_-]+", "-", slug.partition("/")[2]).strip("-")
    )
    if not re.fullmatch(r"[A-Za-z0-9_-]*[A-Za-z0-9][A-Za-z0-9_-]*", name):
        stop("The name may only have letters, digits, - and _. Give another one as --name NAME.")
    branch = args.branch or first_branch(root)
    if not branch:
        stop("Which branch should a run start from? Give it as --branch NAME.")
    folder = root / ".factory" if args.inside else settings_dir()
    files, flow = [folder / f"{name}.json", folder / f"{name}.md"], root / ".github/workflows/software-factory.yml"
    if there := [str(file) for file in files if file.exists() or file.is_symlink()]:
        stop(f"Nothing was written: {', '.join(there)} is already there.")
    if any(path.is_symlink() for file in (*files, flow) for path in (file, *file.parents)):
        stop("Nothing was written: the folder for the settings or the workflow is a link.")
    settings, look = detect(Repo(root), slug, args.owner or slug.partition("/")[0], branch)
    write_json(files[0], settings)
    files[1].write_text(notes(settings), "utf-8")
    if args.inside and not flow.exists():
        flow.parent.mkdir(parents=True, exist_ok=True)
        flow.write_text(workflow(git("rev-parse", "HEAD", cwd=ROOT).strip()), "utf-8")
        files.append(flow)
    said = tell(settings, look, files, name, args.inside)
    if os.environ.get("GITHUB_ACTIONS"):
        show(said)
    else:
        print(visible(said))


if __name__ == "__main__":
    sys.exit(main())
