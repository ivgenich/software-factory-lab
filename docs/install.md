# Try it on your own repository

Two ways, and the first is the short one. It needs one file in your repository, ends at a preview and never opens a pull request.
[A fork](#let-it-open-pull-requests) can open them.

- [What your repository needs](#what-your-repository-needs)
- [A first run that ends at a preview](#a-first-run-that-ends-at-a-preview)
- [Let it open pull requests](#let-it-open-pull-requests)
- [When something goes wrong](#when-something-goes-wrong)
- [The settings](#the-settings): a fixed branch, Jest, Vitest, pytest, a build step, time limits
- [Start by label, and again after an answer](#start-by-label-and-again-after-an-answer)

Read [SECURITY.md](../SECURITY.md) before you let it open pull requests or start by label. Some parts have
[not run on GitHub end to end yet](how-it-works.md#what-has-not-run-end-to-end-yet).

## What your repository needs

- **Tests that work without a network**, in Python 3.12 or later with pytest or unittest, or in Node.js with Jest or Vitest.
- **Text that tells the agents your rules**: `AGENTS.md` or `CLAUDE.md`. Without one they get `CONTRIBUTING.md` or the README.

It can be public or private. The logs, the preview and the artifacts of a run, with the whole change in them, are as public as the
repository it runs in.

## A first run that ends at a preview

1. **Add this file** to your repository's default branch as `.github/workflows/software-factory.yml`. COMMIT, in two places, is the
   full hash of the commit of [a release](https://github.com/ivgenich/software-factory-lab/releases) that you have read. Use the hash and
   not the tag: a tag can be moved to other code, and this workflow gets your API key.

```yaml
name: Software factory
on:
  workflow_dispatch:
    inputs:
      issue: {type: number, default: 0}
      budget_usd: {type: number, default: 5}
permissions: {}
jobs:
  start: # free: writes the settings, or checks the ones that are there
    if: ${{ inputs.issue == 0 }}
    uses: ivgenich/software-factory-lab/.github/workflows/start.yml@COMMIT
    permissions: {contents: write} # for the branch with the settings; the job that checks them can only read
  line:
    if: ${{ inputs.issue != 0 }}
    uses: ivgenich/software-factory-lab/.github/workflows/line.yml@COMMIT
    permissions: {contents: read, issues: read}
    with:
      target: project
      own_settings: true
      issue: ${{ fromJSON(inputs.issue) }} # the form gives text, and line.yml wants a number
      budget_usd: ${{ fromJSON(inputs.budget_usd) }}
    secrets:
      ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

2. **Start it** from the Actions tab and leave the issue at 0. It uses no AI and no key. It works out how your repository is installed,
   tested and checked, puts that in `.factory/project.json` and `.factory/project.md` on a new branch `factory-settings`, and tries
   it: one test module and all of the checks, on your own code. The job `settings` says what it found and what to look at.
3. **Read the two files and merge them.** The run's page has the link. When the check failed, its message names what does not work:
   repair that on the branch, choose the branch under "Run workflow" and start again. [The settings](#the-settings) has every key.
4. **Add the secret `ANTHROPIC_API_KEY`** (Settings, Secrets and variables, Actions), and set a spend limit on that key in the
   Claude Console.
5. **Start it with the number of an issue.** `budget_usd` is the most the agents may spend together, by Claude Code's own estimate. With
   $3 about 6 of the 10 coders in [experiment 10](../experiments/010/README.md) would have been stopped, worked out from their costs. The
   pull request it would open is on the run's page. Nothing is written to your repository.
6. **Take the change**, when you want it. The page ends a change with the commands for your run, to use in a clone of your repository with the
   [GitHub CLI](https://cli.github.com) signed in. They look like this, and nothing is committed or pushed:

```sh
gh run download RUN --repo OWNER/REPOSITORY --name coder --dir ../factory-run-RUN
git fetch origin BASE
git switch --create factory/issue-N BASE
git apply --index ../factory-run-RUN/change.patch
```

After a repair that passed, the name is `repair` in the place of `coder`. GitHub keeps these files for 90 days, unless your
repository's settings say otherwise.

What it guesses comes from lockfiles, `pyproject.toml`, `package.json` and the linters that your workflows run. It is a guess, so read
`setup`, `checks` and `forbidden_paths`. A mistake in the settings stops a run before it costs money. No change may touch `.factory/` or
`.github/`.

## Let it open pull requests

This runs in a fork of this repository, for a **public** target that belongs to the account that owns the fork.

**The fork**

1. Fork this repository and turn on Actions in the fork (its Actions tab asks).
2. Put the settings in `targets/NAME.json` and `targets/NAME.md`. When you have the two files in `.factory/`, copy them. Otherwise, in a
   clone of the fork and with Python 3.12 or later, `python3 -m factory.new_target --repo PATH-TO-YOUR-CHECKOUT` writes them.
   Leave the two `coach-mcp-for-garmin` files: this repository's own tests use them.
3. Set the repository variable `FACTORY_TARGET` to NAME (Settings, Secrets and variables, Actions, Variables), or type NAME in the
   form each time. No workflow has to be changed.
4. Start `Check target`. It is free, like the check above.
5. Add the secret `ANTHROPIC_API_KEY`, and start `Factory` with an issue number and `dry_run` on, which is the default.

**The right to write**

1. Make a [GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app) with
   read and write access to contents, issues and pull requests, without a webhook, and install it on the target repository only. Its
   name with `[bot]` behind it is `app_login` in your settings file.
2. In your fork make an environment `publish` (Settings, Environments):
   - **Required reviewers: you, with the account that is `owner` in your settings file. Without this nobody is asked, and no real
     run publishes anything.** Leave "Prevent self-review" off when you work alone.
   - Deployment branches: only `main`.
   - Secret `FACTORY_APP_KEY`: the App's private key.
   - Variables `FACTORY_APP_ID`, `FACTORY_GIT_NAME` and `FACTORY_GIT_EMAIL`. The email has to be a GitHub noreply address.
3. When your repository's rules for agents forbid pushing, add a line that lets the publish job push `factory/issue-N` and open a
   draft pull request.
4. Start `Factory` with `dry_run` off. It stops before the publish job and asks for your approval, with the whole change on the page.
5. Read the change. **Put the approval code from the top of that page in the comment when you approve**: without it nothing is
   published. A comment on the issue and its label need the same approval.

The jobs may also propose [lessons](how-it-works.md#release-note-and-lessons) as a draft pull request to your fork. When Actions may
not open pull requests there (Settings, Actions, General), the job gives a link that opens it by hand.

## When something goes wrong

The run's page says what happened. Nothing below writes to the target by itself.

| What you see | What it means | What to do |
| --- | --- | --- |
| "Not started: ..." | `intake` refused, for example because the issue is closed, no branch fits, or `factory/issue-N` is already there. Nothing was spent | Do what it says. To run an issue again, delete that branch first |
| "NOT_FINISHED: not started" and "The target is not ready: ..." | `check` found that the settings, the setup, the tests or the checks do not work on the target's own code. No agent ran and nothing was spent | Repair what it names, on the base branch or in the settings |
| "The factory needs an answer before it can go on" | The issue leaves something open | Answer in a comment on the issue and start again: the new run reads the question and your answer |
| "The agent used up its share of the budget" | It stopped in the middle | Start again with a higher `budget_usd` |
| "The agent hit an error" | For example a wrong or empty API key, a service that was down, or a model that is gone | The line "The agent failed" in that job's log says which |
| "the gate refused it" | The change breaks a rule for changes, such as a file it may not touch or too many lines. The rows below say which | Read `change.patch` in the run's artifact `coder`, or split the issue |
| "it did not pass the checks" | The proof or a check failed, and the comment says which | Read `change.patch` in the run's artifact `coder`, or say more in the issue |
| "its checks did not run to their end" | The machine or an install failed, or a test or check was stopped at its time limit. No test failed | Reject the approval and start a new run. When it names a test that was stopped, read `change.patch` in the artifact `coder`: it may never end |
| "REVIEW_FAILED" | The change passed, but the review ran out of time or budget or gave no usable answer. Nothing is published | "Re-run failed jobs" starts the review again. After a spent budget, start a new run with a higher `budget_usd` |
| "Not finished: GitHub answered ..." | Publishing stopped halfway | "Re-run failed jobs": it goes on from the branch or the pull request that is already there |
| "Not published: no valid approval ..." | The comment of the approval had no code or another one, or somebody else approved | "Re-run failed jobs", and approve with the code from the top of the preview |
| "Not published: the push of factory/issue-N ... failed" | GitHub refused the branch: the App may not write to contents there, or a rule of the target forbids such a branch. Git's own words are at the end | Give the App that right, or let it create `factory/*`. Then "Re-run failed jobs" |
| "`...` is no setting" | A misspelled or unknown name in the settings file. No agent ran and nothing was spent | Use the name it suggests, or take the line out |
| "the fix may be right all the same, if it is in ..." | The fix may be in a file that the proof does not count as code, such as a `.json` file, so no test could fail without it | Add its ending to `code_suffixes` and start again |
| "Not published: ..." | For example the issue was closed or the branch released while the run waited, or another change is on `factory/issue-N` | Do what it says, and start a new run when it is still wanted |
| An approval nobody gave | GitHub drops it after 30 days | Start a new run |

What one run cost is in its pull request or comment. It says "at least" when one agent gave no cost. For all runs together, look in
the Claude Console.

## The settings

[`target-template.json`](target-template.json) has every key a target must have. These are the ones that depend on the project, and
`new_target` fills in most of them.

**Branch and languages**

- `"base_branch_pattern": "^main$"` starts from one fixed branch instead of a release candidate.
- `node` installs that version of Node.js, next to Python.
- `code_suffixes` says which files are code (`.py` if missing). The proof puts these back to see the new tests fail. When bugs can also
  sit in data, add its endings: `[".py", ".json"]`.
- `test_build` runs before the tests each time the code changes, for packages that others read compiled.
- The breaks on purpose know only Python. For other languages the pull request says that this was not measured.

**Test runners.** The target that comes with this repository uses `unittest`. pytest has run on one small
[demo project](https://github.com/ivgenich/software-factory-demo), whose settings are in `targets/`. Vitest was tested with recorded reports
and tried in the jail, and no real target uses it yet.

- `test_format: "jest"` reads Jest's own report. `test_command` then holds `{report}` and `{path}`, and runs in the package of the
  test, so a monorepo works. `review_test_name` is the file name of the reviewer's tests; they go beside the first test the change
  touches. Tested with Jest 30.5.2: `["npx", "jest", "--json", "--outputFile={report}", "--runTestsByPath", "{path}"]`.
- `test_format: "vitest"` is the same as Jest, with
  `["npx", "vitest", "run", "--reporter=json", "--outputFile={report}", "{path}"]`. Tested with Vitest 5.1.2. Vitest also runs each
  file whose path contains `{path}`: when such a file fails, the module you asked for does not pass either. An unhandled error beside a
  test that failed before the change is not in its report.
- A test that is expected to fail (`test.failing` in Jest, `test.fails` in Vitest) proves nothing: both reports call it passed. When the
  factory cannot see from the text which tests these are, no test of that module counts.
- `test_format: "pytest"` reads the JUnit report of pytest. `test_command` is then
  `["python", "-B", "-m", "pytest", "--junitxml={report}", "{path}"]`, run in `test_cwd`, and `review_test_name` something like
  `test_review_finding_{number}.py`. `setup` has to install pytest and the plugins your tests use. Tested with pytest 9.2.0. When
  only a fixture fails, the test itself has not failed: on the old code that is WEAKER EVIDENCE.

**Time**

- `suite_minutes` (10 if missing, at most 15, 0 turns it off): after a change passed, every module that `test_paths` fits runs
  without and with the change, this long at most for each side. The pull request names what fails now and did not before, and then says
  NEEDS_REVIEW. It stops nothing.
- `triage_setup: false` starts triage without the target's `setup`. That saves its time in each run, but triage can then only read the
  code and not try it. [Experiment 3](../experiments/003/README.md) measured triage with the setup.

## Lessons from what you refuse

With the repository variable `FACTORY_LEARN` = `on`, `watch.yml` also starts `Learn` when you
[refuse a change or report a bug in one](how-it-works.md#release-note-and-lessons). It waits until you have written nothing more for 10
minutes, looks back 7 days, starts at most 5 in 24 hours and spends at most $0.25 on each. New words from you start it again. It opens a
draft pull request with the lessons in your fork. By hand, start `Learn` with the number of the pull request, or the id of the run.

## Start by label, and again after an answer

Both are off in a new copy, and each has its own repository variable:

- `FACTORY_AUTOSTART` = `on`: `watch.yml` starts a real run for each open issue that has the label `factory`.
- `FACTORY_RERUN` = `on`, beside the first one: also for each issue where the owner answered a run that stopped.

A run may spend at most $5, and there are at most 5 runs in 24 hours, with the ones you started by hand. The publish job still needs
your approval with the code.

- The label and the answer count only when the owner of the target gave them, the label after the issue was opened. An issue form
  or an app cannot.
- An answer is any comment by the owner after the comment of the last run, when that run ended without a pull request. It needs no
  label, and counts for 7 days. The new run reads what the last one asked, too.
- A title or body changed after the label or the answer does not run until there is a new one.
- One label or answer is one run. Take the label off and set it again for another one.
- A run that `intake` or `check` stopped has still used up the label. Set it again.
- GitHub mails you about a failed run only when you started it. For one that `watch.yml` started, the job `tell` opens an issue in your
  fork instead, with a link to the run. A fork has no issues until you turn them on: Settings, General, Features. A run that GitHub
  cannot start at all has no jobs, so nothing tells you.
- The label `no-factory` keeps an issue out of all this.
- `watch.yml` asks GitHub for a look every 15 minutes, but GitHub starts scheduled workflows when it has room: in this repository only
  3 times in the first 23 hours. So a run can start hours after the label. In a public repository GitHub also turns schedules off after
  60 days without activity. Then a label does nothing: turn `Watch` on again in the Actions tab, or start `Factory` by hand.
- Known gap: a text changed between this check and `intake`, usually seconds, is not noticed. The run's page shows the text the agents
  got, and your approval of the result is the last guard.

Start `Watch` by hand to see what it would start, without starting it.
