"""An experiment: past fixes of a target, played again by different versions of the factory.

    python -m factory.experiment matrix --experiment 001 --round pilot
    python -m factory.experiment room --experiment 001 --round pilot      (is there budget left for one more run?)
    python -m factory.experiment task --experiment 001 --case 5 --out FILE
    python -m factory.experiment grade --experiment 001 --case 5 --variant line \\
        --repo DIR --fix DIR --run DIR --out FILE
    python -m factory.experiment check --experiment 001 --case 5 --repo DIR --fix DIR
    python -m factory.experiment report --experiment 001 --round pilot --rows DIR

--repo is a checkout of the commit before the real fix, --fix one of the fix itself. The agent never sees the fix.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from factory import gate, verify
from factory.common import ROOT, GitHub, git, load_target, set_output, write_json
from factory.intake import task_text

VARIANTS = {"single": "single", "line": "coder", "planned": "coder"}  # variant -> prompt in agent/
TESTS = Path("ext/tests")
READY = "prediction is written down: yes"


def folder(experiment: str) -> Path:
    if not experiment.isdigit():
        raise ValueError(f"bad experiment: {experiment!r}")
    return ROOT / "experiments" / experiment


def load(experiment: str) -> dict[str, Any]:
    return json.loads((folder(experiment) / "cases.json").read_text("utf-8"))


def find(plan: dict[str, Any], case: int) -> dict[str, Any]:
    return next(row for row in plan["cases"] if row["case"] == case)


def matrix(plan: dict[str, Any], name: str) -> list[dict[str, Any]]:
    wanted = plan["rounds"][name]
    return [
        {"case": case, "variant": variant, "prompt": VARIANTS[variant], "repeat": repeat}
        | {key: find(plan, case)[key] for key in ("before", "fix", "python")}
        for repeat in range(1, wanted["repeats"] + 1)
        for case in wanted["cases"]
        for variant in wanted["variants"]
    ]


def spent(names: list[str], cap: float) -> float:
    """The cost of the finished runs, from the names of their cost artifacts. An unknown cost counts as the cap."""
    total = 0.0
    for name in names:
        if name.startswith("cost-"):
            value = name.rsplit("-", 1)[1]
            total += float(value) if value.replace(".", "", 1).isdigit() else cap
    return total


def cap(plan: dict[str, Any], name: str) -> float:
    """What one run may cost. A round can set less than the whole experiment."""
    return plan["rounds"][name].get("cap_usd", plan["cap_usd"])


def has_room(plan: dict[str, Any], name: str, names: list[str]) -> bool:
    """Every run that may be going on now can reach its cap, and the round still stays under its stop."""
    wanted, most = plan["rounds"][name], cap(plan, name)
    return spent(names, most) + wanted["parallel"] * most <= wanted["stop_usd"]


def case_task(experiment: str, case: int) -> str:
    title, _, body = (folder(experiment) / "issues" / f"{case:02}.md").read_text("utf-8").partition("\n")
    return task_text({"number": case, "title": title.removeprefix("# ").strip(), "body": body.strip()}, [])


def files_in(root: Path) -> dict[str, bytes]:
    skip = "__pycache__"
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file() and skip not in p.parts}


def hidden_modules(repo: Path, fix: Path) -> list[str]:
    """The test modules the real fix added or changed."""
    old, new = files_in(repo / TESTS), files_in(fix / TESTS)
    return sorted(n for n in new if n.startswith("test_") and n.endswith(".py") and old.get(n) != new[n])


def run_module(name: str, repo: Path, target: dict[str, Any], may_be_empty: bool, only: str) -> tuple[bool, str]:
    command = [part.replace("{name}", name) for part in target["test_command"]] + (["-k", only] if only else [])
    passed, tail = verify.run(command, repo / target["test_cwd"])
    # Python counts a module without tests, such as a helper named test_*.py, as a failure.
    return passed or (may_be_empty and tail.rstrip().endswith("NO TESTS RAN")), tail


def failing(
    names: list[str], repo: Path, target: dict[str, Any], may_be_empty: bool = False, only: str = ""
) -> list[str]:
    """The modules that fail, each tried once more alone, so a slow neighbour does not decide a case."""
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        first = dict(
            zip(names, pool.map(lambda n: run_module(n, repo, target, may_be_empty, only)[0], names), strict=True)
        )
    bad = []
    for name in (n for n in names if not first[n]):
        passed, tail = run_module(name, repo, target, may_be_empty, only)
        if not passed:
            verify.show(tail[-verify.TAIL :], f"--- {name}: fail")
            bad.append(name)
    return bad


def copy(repo: Path, to: Path) -> None:
    """A copy of a checkout. git compares file times and inodes first, so its index has to learn the new ones."""
    shutil.copytree(repo, to, symlinks=True)
    git("update-index", "--refresh", cwd=to)


def with_hidden_tests(repo: Path, fix: Path, patch: Path | None, work: Path) -> Path:
    """A copy of REPO with the patch, and with the fix's whole test folder in place of any other."""
    copy(repo, work)
    if patch is not None and patch.stat().st_size:
        gate.apply_patch(patch, work)
    shutil.rmtree(work / TESTS)
    shutil.copytree(fix / TESTS, work / TESTS, symlinks=True)
    return work


def score(repo: Path, fix: Path, patch: Path | None, target: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    """The hidden tests first; the target's other test modules only when those pass.

    A case's "left_out" names modules that fail on the target's own code, before and after the real fix.
    """
    with gate.scratch() as tmp:
        try:
            work = with_hidden_tests(repo, fix, patch, Path(tmp) / "work")
        except RuntimeError as error:
            return {"hidden_failed": [f"the patch does not apply: {error}"], "others_failed": [], "correct": False}
        hidden = hidden_modules(repo, fix)
        hidden_failed = failing(hidden, work, target, only=case.get("only", ""))
        others: list[str] = []
        if not hidden_failed:
            rest = sorted(
                p.name for p in (work / TESTS).glob("test_*.py") if p.name not in [*hidden, *case.get("left_out", [])]
            )
            others = failing(rest, work, target, may_be_empty=True)
    return {"hidden_failed": hidden_failed, "others_failed": others, "correct": not hidden_failed and not others}


def would_publish(repo: Path, patch: Path, target: dict[str, Any]) -> bool:
    """What the factory's verify job says. Checks that already fail on the old commit are left out."""
    with gate.scratch() as tmp:
        clean, work = Path(tmp) / "clean", Path(tmp) / "work"
        copy(repo, clean)
        copy(repo, work)
        checks = [c for c in target["checks"] if verify.run(c, clean)[0]]
        print(f"checks that pass on the old commit: {len(checks)} of {len(target['checks'])}")
        return bool(verify.verify(patch, work, target | {"checks": checks})["ok"])


def code_lines(repo: Path, patch: Path) -> int:
    """Changed lines of code: Python files that are not tests."""
    with gate.scratch() as tmp:
        work = Path(tmp) / "work"
        copy(repo, work)
        gate.apply_patch(patch, work)
        rows = gate.changed_files(work)
    return sum(r["lines"] or 0 for r in rows if r["path"].endswith(".py") and "/tests/" not in r["path"])


def fix_patch(repo: Path, fix: Path, out: Path) -> Path:
    """The real fix as a patch, made from the two checkouts."""
    with gate.scratch() as tmp:
        work = Path(tmp) / "work"
        copy(repo, work)
        for path in (p for p in work.iterdir() if p.name != ".git"):
            shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()
        shutil.copytree(fix, work, symlinks=True, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git"))
        # An empty index makes git read every file: one of the same size and time as before would look unchanged.
        git("read-tree", "--empty", cwd=work)
        git("add", "--all", "--force", ".", cwd=work)
        out.write_text(git("diff", "--cached", "--binary", "--no-renames", "HEAD", cwd=work), "utf-8")
    return out


def grade(plan: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    target, case = load_target(plan["target"]), find(plan, args.case)

    def read(name: str) -> dict[str, Any]:
        path = args.run / name
        return json.loads(path.read_text("utf-8")) if path.exists() else {}

    cost, result, patch = read("cost.json"), read("result.json"), args.run / "change.patch"
    row = {"case": args.case, "variant": args.variant, "repeat": args.repeat, "status": result.get("status")}
    row |= {"cost_usd": cost.get("cost_usd"), "turns": cost.get("turns")}
    row |= {"ran": bool(cost), "opened": False, "correct": False, "gate_ok": False, "code_lines": 0}
    if not cost or not patch.exists() or not patch.stat().st_size:
        return row
    row |= score(args.repo, args.fix, patch, target, case)
    try:
        row |= {"gate_ok": would_publish(args.repo, patch, target), "code_lines": code_lines(args.repo, patch)}
    except RuntimeError as error:
        verify.show(str(error))
    done = result.get("status") == "done"
    row["opened"] = done and (row["gate_ok"] or args.variant == "single")
    return row


def check(plan: dict[str, Any], args: argparse.Namespace) -> None:
    """A case is usable when its hidden tests fail before the fix and everything passes after it. No AI runs."""
    target, case = load_target(plan["target"]), find(plan, args.case)
    before = score(args.repo, args.fix, None, target, case)
    with gate.scratch() as tmp:
        patch = fix_patch(args.repo, args.fix, Path(tmp) / "fix.patch")
        after = score(args.repo, args.fix, patch, target, case)
    print(json.dumps({"case": args.case, "before": before, "after": after}, indent=2))
    if before["correct"] or not after["correct"]:
        raise SystemExit(f"case {args.case} is not usable")


def table(rows: list[dict[str, Any]]) -> str:
    lines = [
        "| Variant | Runs | Right fix opened | Wrong fix opened | Right fix stopped | No fix | Cost | Per right fix |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for variant in sorted({r["variant"] for r in rows}, reverse=True):
        mine = [r for r in rows if r["variant"] == variant and r["ran"]]
        right = sum(r["opened"] and r["correct"] for r in mine)
        wrong = sum(r["opened"] and not r["correct"] for r in mine)
        stopped = sum(r["correct"] and not r["opened"] for r in mine)
        cost = sum(r["cost_usd"] or 0 for r in mine)
        each = f"${cost / right:.2f}" if right else "none"
        rest = len(mine) - right - wrong - stopped
        lines.append(f"| {variant} | {len(mine)} | {right} | {wrong} | {stopped} | {rest} | ${cost:.2f} | {each} |")
    lines += ["", "| Case | Variant | Run | Opened | Correct | Gate | Turns | Cost | Code lines | Failed |"]
    lines += ["| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in sorted(rows, key=lambda r: (r["case"], r["variant"], r["repeat"])):
        failed = ", ".join([*r.get("hidden_failed", []), *r.get("others_failed", [])]).replace("|", "/")[:200]
        cost = "unknown" if r["cost_usd"] is None else f"${r['cost_usd']:.2f}"
        words = ["yes" if r[k] else "no" for k in ("opened", "correct", "gate_ok")]
        cells = [r["case"], r["variant"], r["repeat"], *words, r["turns"], cost, r["code_lines"], failed]
        lines.append("| " + " | ".join(str(c) for c in cells) + " |")
    missed = [r for r in rows if not r["ran"]]
    if missed:
        lines += ["", f"{len(missed)} runs did not start or gave no answer; they are not counted above."]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["matrix", "room", "task", "grade", "check", "report"])
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--round")
    parser.add_argument("--case", type=int)
    parser.add_argument("--variant", choices=sorted(VARIANTS))
    parser.add_argument("--repeat", type=int, default=1)
    for name in ("--repo", "--fix", "--run", "--rows", "--out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    plan = load(args.experiment)
    if args.step == "matrix":
        if f"{READY}\n" not in (folder(args.experiment) / "prediction.md").read_text("utf-8"):
            raise SystemExit(f"Not started: prediction.md has no line that ends with {READY!r}.")
        target = load_target(plan["target"])
        wanted = plan["rounds"][args.round]
        set_output(matrix=json.dumps(matrix(plan, args.round)), parallel=str(wanted["parallel"]))
        set_output(repo=target["repo"], target=plan["target"], cap=str(cap(plan, args.round)))
    elif args.step == "room":
        api = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
        names, page = [], 1
        while part := api.call("GET", f"actions/runs/{os.environ['GITHUB_RUN_ID']}/artifacts?per_page=100&page={page}")[
            "artifacts"
        ]:
            names += [row["name"] for row in part]
            page += 1
        print(f"spent so far: ${spent(names, cap(plan, args.round)):.2f}")
        if not has_room(plan, args.round, names):
            raise SystemExit("Not started: the round's stop is near.")
    elif args.step == "task":
        args.out.write_text(case_task(args.experiment, args.case), "utf-8")
    elif args.step == "grade":
        row = grade(plan, args)
        write_json(args.out, row)
        print(json.dumps(row))
    elif args.step == "check":
        check(plan, args)
    else:
        rows = [json.loads(p.read_text("utf-8")) for p in sorted(args.rows.rglob("*.json"))]
        text = f"# Experiment {args.experiment}, round {args.round}\n\n{table(rows)}"
        print(text + "\n" + "\n".join(json.dumps(r) for r in rows))
        if page := os.environ.get("GITHUB_STEP_SUMMARY"):
            Path(page).write_text(text, "utf-8")


if __name__ == "__main__":
    main()
