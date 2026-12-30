# Try it on your own repository

In this order: check that it fits, do a dry run that writes nothing, and only then let it open pull requests.

- [What your repository needs](#what-your-repository-needs)
- [A first run that writes nothing](#a-first-run-that-writes-nothing)
- [Let it open pull requests](#let-it-open-pull-requests)
- [When something goes wrong](#when-something-goes-wrong)
- [Another kind of target](#another-kind-of-target): a fixed branch, Jest, Vitest, pytest, a build step, time limits
- [A private target](#a-private-target)
- [Start by label, and again after an answer](#start-by-label-and-again-after-an-answer)

Read [SECURITY.md](../SECURITY.md) before you let it open pull requests or start by label. Some parts have
[not run on GitHub end to end yet](how-it-works.md#what-has-not-run-end-to-end-yet).

## What your repository needs

- **It is public**, when it runs from your fork. The `intake` job reads it without a key of yours, and the logs of a run, with the
  whole change in them, are as public as the fork. [A private one](#a-private-target) runs the same jobs in its own Actions.
- **It belongs to the account that owns the fork**, if runs should open pull requests: the publish job asks for its token there.
- **Python 3.12 or later, with tests that print what `unittest` prints**, or
  [pytest, or Node.js with Jest or Vitest](#another-kind-of-target). The proof reads that output.
- **A file of rules for agents**, `AGENTS.md` or another name. It can be short.
- **Tests that work without a network.** The proof and the checks run shut in.

## A first run that writes nothing

The settings that come with this repository are for one target, `coach-mcp-for-garmin`. To use yours:

1. **Fork this repository** and turn on Actions in the fork (its Actions tab asks).
2. **Describe your repository.** Copy [`docs/target-template.json`](target-template.json) to `targets/NAME.json` and fill it in: how
   to install what the tests need, how to run one test module (`{name}` is its file name), the checks every change has to pass, and
   the files no change may touch. Write `targets/NAME.md`: a few lines for the agents on where tests go and how to run them.
   Leave the two `coach-mcp-for-garmin` files: this repository's own tests use them.
3. **Put NAME in the workflows**: `options` in `factory.yml`, `try-notes.yml` and `check-target.yml`, the default in
   `check-target.yml`, and `--target` in `watch.yml`.
4. **Start `Check target`** from the Actions tab. It uses no AI and no key. It installs your repository, runs one test module and all
   checks on your own code, and names what does not work. "Ready for a dry run" is about step 6, not about opening pull requests.
5. **Add the secret `ANTHROPIC_API_KEY`** (Settings, Secrets and variables, Actions), and set a spend limit on that key in the
   Claude Console.
6. **Start `Factory`** with an issue number of your repository and `dry_run` on, which is the default. `budget_usd` is the most the
   agents may spend together, by Claude Code's own estimate. Nothing is written to your repository: the pull request it would open
   is on the run's page.

A mistake in the settings stops a run before it costs money.

## Let it open pull requests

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
| "Not published: ..." | For example the issue was closed or the branch released while the run waited, or another change is on `factory/issue-N` | Do what it says, and start a new run when it is still wanted |
| An approval nobody gave | GitHub drops it after 30 days | Start a new run |

What one run cost is in its pull request or comment. It says "at least" when one agent gave no cost. For all runs together, look in
the Claude Console.

## Another kind of target

These keys go in the target's `.json`.

**Branch and languages**

- `"base_branch_pattern": "^main$"` starts from one fixed branch instead of a release candidate.
- `node` installs that version of Node.js, next to Python.
- `code_suffixes` says which files are code (`.py` if missing). The proof puts these back to see the new tests fail.
- `test_build` runs before the tests each time the code changes, for packages that others read compiled.
- The breaks on purpose know only Python. For other languages the pull request says that this was not measured.

**Test runners.** The target that comes with this repository uses `unittest`. pytest and Vitest were tested with recorded reports and
tried in the jail, and no real target uses them yet.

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

## A private target

The logs, the preview and the artifacts of a run are as public as the repository it runs in. A private repository therefore runs the
same jobs in its own Actions, so that they stay there. It needs its settings in `.factory/NAME.json` and `.factory/NAME.md` on its
base branch, its own secret `ANTHROPIC_API_KEY`, and this workflow:

```yaml
name: Software factory
on:
  workflow_dispatch:
    inputs:
      issue: {type: number, default: 0}
      budget_usd: {type: number, default: 3}
permissions: {}
jobs:
  check: # free: do the settings, the setup and the checks work on the code as it is?
    if: ${{ inputs.issue == 0 }}
    uses: ivgenich/software-factory-lab/.github/workflows/check-target.yml@COMMIT
    permissions: {contents: read}
    with: {target: NAME, own_settings: true}
  line:
    if: ${{ inputs.issue != 0 }}
    uses: ivgenich/software-factory-lab/.github/workflows/line.yml@COMMIT
    permissions: {contents: read, issues: read}
    with:
      target: NAME
      own_settings: true
      issue: ${{ fromJSON(inputs.issue) }} # the form gives text, and line.yml wants a number
      budget_usd: ${{ fromJSON(inputs.budget_usd) }}
    secrets:
      ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

COMMIT is the full hash of a commit of this repository that you have read. Start the workflow without an issue number first: that
only checks the settings and spends nothing on AI.

**A run ends at the preview.** It shows the pull request and opens none. No change may touch `.factory/` or `.github/`.

## Start by label, and again after an answer

This is off. When the repository variable `FACTORY_AUTOSTART` is `on`, `watch.yml` looks about every 15 minutes. It starts a real run
for each open issue that has the label `factory`, and for each one where the owner answered a run that stopped: at most $3 a run and
5 runs in 24 hours, with the ones you started by hand. The publish job still needs your approval with the code.

- The label and the answer count only when the owner of the target gave them, the label after the issue was opened. An issue form
  or an app cannot.
- An answer is any comment by the owner after the comment of the last run, when that run ended without a pull request. It needs no
  label, and counts for 7 days. The new run reads what the last one asked, too.
- A title or body changed after the label or the answer does not run until there is a new one.
- One label or answer is one run. Take the label off and set it again for another one.
- A run that `intake` or `check` stopped has still used up the label. Set it again.
- The label `no-factory` keeps an issue out of all this.
- GitHub starts scheduled workflows when it has room, sometimes hours late, and turns them off after 60 days without activity in a
  public repository. Then a label does nothing: turn `Watch` on again in the Actions tab, or start `Factory` by hand.
- Known gap: a text changed between this check and `intake`, usually seconds, is not noticed. The run's page shows the text the agents
  got, and your approval of the result is the last guard.

Start `Watch` by hand to see what it would start, without starting it.
