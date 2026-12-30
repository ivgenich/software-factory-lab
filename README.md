# software-factory-lab

One GitHub issue in, one draft pull request or one comment out. Claude agents do the thinking (a classifier, triage, a coder,
a reviewer, and two that write the release note and the lessons), plain scripts check their work, and a person approves the
result before anything is written to the target repository.

Its first real run turned [an issue](https://github.com/ivgenich/coach-mcp-for-garmin/issues/47) into
[a draft pull request](https://github.com/ivgenich/coach-mcp-for-garmin/pull/48) for about $0.27, before there was a reviewer.
A dry run of the whole line on another issue [cost $0.74](https://github.com/ivgenich/software-factory-lab/actions/runs/52593765122).

- [Try it on your own repository](#try-it-on-your-own-repository): what it needs, and a first run that writes nothing
- [How a run goes](#how-a-run-goes)
- [When something goes wrong](#when-something-goes-wrong)
- [Limits](#limits): what it does not protect you from
- [Folders](#folders) and [experiments](experiments/): what was measured, with the results

## Try it on your own repository

What your repository has to be today:

- **Public**, when it runs here: the first job reads it without a key of yours, and the logs of a run, with the whole change in
  them, are as public as this repository. [A private one](#a-private-target) runs the same jobs in its own Actions.
- **Python 3.12 or later, with tests that print what `unittest` prints**, or [pytest, or Node.js with Jest or
  Vitest](#another-kind-of-target). The proof reads that output.
- With a file of rules for agents (`AGENTS.md` or another name). It can be short.

The settings that come with this repository are for one target, `coach-mcp-for-garmin`. To use yours:

1. **Fork this repository** and turn on Actions in the fork (its Actions tab asks).
2. **Describe your repository.** Copy [`docs/target-template.json`](docs/target-template.json) to `targets/NAME.json` and fill it
   in: how to install what the tests need, how to run one test module (`{name}` is its file name), the checks every change has to
   pass, and the files no change may touch. Write `targets/NAME.md`: a few lines for the agents on where tests go and how to run them.
   Leave the two `coach-mcp-for-garmin` files: this repository's own tests use them.
3. **Put NAME in the workflows**: `options` in `factory.yml`, `try-notes.yml` and `check-target.yml`, the default in `check-target.yml`
   and `--target` in `watch.yml`.
4. **Start `Check target`** from the Actions tab. It costs nothing: it installs your repository, runs one test module and all checks
   on your own code, and names what does not work. "Ready for a dry run" is about step 6, not about opening pull requests.
5. **Add the secret `ANTHROPIC_API_KEY`** (Settings, Secrets and variables, Actions), and set a spend limit on that key in the
   Claude Console.
6. **Start `Factory`** with an issue number of your repository and `dry_run` on, which is the default. It spends at most `budget_usd`
   and writes nothing: the pull request it would open is on the run's page.

### To let it open pull requests

1. Make a [GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app) with
   read and write access to contents, issues and pull requests, without a webhook, and install it on the target repository only. Its
   name with `[bot]` behind it is `app_login` in your settings file.
2. In this repository make an environment `publish` (Settings, Environments):
   - **Required reviewers: you, with the account that is `owner` in your settings file. Without this nobody is asked, and no real
     run publishes anything.** Leave "Prevent self-review" off when you work alone.
   - Deployment branches: only `main`.
   - Secret `FACTORY_APP_KEY`: the App's private key. Variables `FACTORY_APP_ID`, `FACTORY_GIT_NAME` and `FACTORY_GIT_EMAIL`, which has
     to be a GitHub noreply address.
3. When your repository's rules for agents forbid pushing, add a line that lets the publish job push `factory/issue-N` and open a
   draft pull request.
4. Start `Factory` with `dry_run` off. It stops before the publish job and asks for your approval, with the whole change on the page.
   Put the approval code from the top of that page in the comment when you approve: without it nothing is published.

## How a run goes

| Job | What it does | Secret | Can write to the target |
| --- | --- | --- | --- |
| intake | Reads the issue, the owner's comments and what an earlier run asked, picks the branch to start from: the newest one that fits `base_branch_pattern` and has no tag yet | none | no |
| check | Free: runs the target's setup, one of its test modules and all of its checks on its own code. If one fails, every change would fail too, so no agent starts and the page of the run says why | none | no |
| classify | One question to a small model without tools: what kind of issue is this? A duplicate of an open issue ends the run with one comment, a reply that only says thanks ends it without one | Claude API key | no |
| triage | Runs beside `classify`. An agent without an edit tool looks whether there is something to do and whether it is clear. If not, the run ends with one comment | Claude API key | no |
| build | One agent writes a proof test and the fix; its changes become a patch | Claude API key | no |
| verify | Only for a change the coder calls done. Checks the patch, runs its tests on the old and the new code, then the linters, all shut in without network and away from the script that judges them. A change that passed is then broken on purpose, to see [what its tests do not notice](experiments/007/README.md); that is only information | none | no |
| review | Starts beside `verify`, so it is paid for even when the checks then fail. Runs the gate first; then a second agent tries to break the change. Its verdict counts only for a change that passed. It sees the issue and the change, not what the coder says. For each problem that must be repaired it writes a test | Claude API key | no |
| prove | Runs the reviewer's tests on the change: does each problem really [show up](experiments/008/README.md)? After a repair they run again | none | no |
| repair | Only when the reviewer showed a problem: the coder gets the findings once, and `verify` runs again | Claude API key | no |
| release-note | An agent that can only read files says in plain words what users will notice, or that they will notice nothing | Claude API key | no |
| lessons | Only when the reviewer showed a problem: an agent that can only read files proposes a rule or a test that would have caught it earlier | Claude API key | no |
| preview | Shows the approval code, the pull request, the whole change and the issue as the agents read it on the run's page | none | no |
| publish | Waits for the owner's approval, checks that the owner gave it with the code of exactly these files, that the issue is still open and the branch not released, and checks the patch again, then opens one draft pull request or writes one comment | GitHub App key | yes |
| propose-lessons | After publishing: puts the proposed lessons in a draft pull request to this repository | none | no, only here |

Every run ends with one word, on its page, in the pull request and in the comment. CHECKS_PASSED: a test that failed on the old code
passes now, the target's checks pass and the reviewer approved; that is not proof that the change is right. NEEDS_REVIEW: a change
passed, and a person has to decide about something: what the reviewer blocked, a repair nobody reviewed, weaker evidence, new failures
in the whole suite, unstable tests, old tests that are gone or skipped, or a requirement without a test. UNABLE_TO_FIX: an agent worked,
and the gate, a test or a check refused its change. NOTHING_TO_FIX: a duplicate, already fixed, a question or thanks. NOT_FINISHED: the
run stopped before there was a verdict, for its budget, a time limit, a machine, a failed review, a target that is not ready or an
answer it needs from you. That says nothing about a change.

When the reviewer showed a problem, the draft pull request says NEEDS_REVIEW in its title and at the top: the repair was not reviewed again, or, when no repair passed, it holds the first change with the open
problems listed. A review that ran out of time or budget, or gave no usable answer, ends in REVIEW_FAILED: its job is red, nothing is
published, and the change and the reason stay on the run's page. "Re-run failed jobs" starts the review again.

In [experiment 8](experiments/008/README.md) the repair made 9 of 10 wrong changes right and broke none of the six right ones it got. Do not read an approval as proof: it caught 10 of 10 mistakes that we had planted, but in
[experiment 9](experiments/009/README.md) only 3 of 13 real bugs in old changes.

The kind also gives the issue its label (`bug`, `enhancement`, `question` or `duplicate`), after the same approval.

A classifier or triage that breaks down or gives no answer does not stop a run.
[Experiment 3](experiments/003/README.md) measures triage, [experiment 5](experiments/005/README.md) the classifier.

The publish job runs no code the agents wrote. Nothing here merges or closes an issue.

## When something goes wrong

The run's page says what happened. Nothing below writes to the target by itself.

| What you see | What it means | What to do |
| --- | --- | --- |
| "Not started: ..." | `intake` refused: the issue is closed, no branch fits, or `factory/issue-N` is already there. Nothing was spent | Do what it says. To run an issue again, delete that branch first |
| "NOT_FINISHED: not started" and "The target is not ready: ..." | `check` found that the settings, the setup, the tests or the checks do not work on the target's own code. No agent ran and nothing was spent | Repair what it names, on the base branch or in the settings |
| "The agent used up its share of the budget" | It stopped in the middle | Start again with a higher `budget_usd` |
| "The agent hit an error" | A wrong or empty API key, a service that was down, a model that is gone | The line "The agent failed" in that job's log says which |
| "its checks did not run to their end" | The machine or an install failed, or a test or check was stopped at its time limit. No test failed | Reject the approval and start a new run. When it names a test that was stopped twice, read the change: it may never end |
| "it did not pass the checks" | The proof or a check failed, and the comment says which | Read the change on the run's page, or say more in the issue |
| "Not finished: GitHub answered ..." | Publishing stopped halfway | "Re-run failed jobs": it goes on from the branch or the pull request that is already there |
| "Not published: no valid approval ..." | The comment of the approval had no code or another one, or somebody else approved | "Re-run failed jobs", and approve with the code from the top of the preview |
| "Not published: ..." | The issue was closed or the branch released while the run waited, or another change is on `factory/issue-N` | Start a new run when it is still wanted |
| An approval nobody gave | GitHub drops it after 30 days | Start a new run |

What one run cost is in its pull request or comment. For all runs together, look in the Claude Console.

Every run also leaves the artifact `record`: `record.json` with its outcome and reasons, what each agent used, versions, counts of tests,
checks and findings, and hashes, but no text of an issue or an agent. It is written before you approve and stays true when you never do;
the publish job adds `record-final`, with the approval and the pull request. What is not known is null. Nothing reads it to decide
anything. GitHub deletes it with the run's other artifacts, after 90 days unless the repository's settings say otherwise.

## Release note and lessons

The release note goes into the pull request and into the comment on the issue, where the person who asked reads it. The changelog
entry stays the coder's. `release_note_language` in the target's `.json` sets the language.

A lesson is one line in `targets/NAME.lessons.md`, which every later agent on that target gets. It gets there only when the owner
merges the lessons pull request, because its text began with a public issue: without a person in between, one bad issue could give
orders to every later run. Experiments started after a lesson was merged use it too, so compare them only with each other.

When Actions may not open pull requests here (Settings, Actions, General), the job gives a link that opens it by hand.
`Try notes` runs the two agents again on the files of an earlier run, or on a wrong change of
experiment 2, and publishes nothing.

## Folders

- `.github/workflows/line.yml`: the jobs from `intake` to `preview`; `factory.yml` adds the ones that write.
- `targets/`: one `.json` (settings) and one `.md` (notes for the agent) for each target repository. A mistake in the settings stops a
  run before it costs money.
- `agent/`: the agent's instructions, its sandbox settings, the form of its answer, and `run.sh`.
- `factory/`: the scripts. Python's standard library only. The files `*_experiment.py`, `experiment.py` and `planner.py` are for the
  experiments; no real run uses them.
- `experiments/`: past fixes played again to measure what each station adds. Started by hand with the `Experiment`
  workflow, which has no key to any target.
- `docs/`: the template for a new target.
- `tests/`: `python3 -B -m unittest discover -s tests`. Every pull request runs them, with `ruff`.

## A private target

The logs, the preview and the artifacts of a run here are public. A private repository therefore runs the same jobs in its own
Actions, and nothing of it reaches this one. It needs its settings in `.factory/NAME.json` and `.factory/NAME.md` on its base branch,
its own secret `ANTHROPIC_API_KEY`, and this workflow:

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

Start it without an issue number first: that only checks the settings and costs nothing. A run ends at the preview: it shows the pull request and opens none. No change may touch `.factory/` or `.github/`.

## Another kind of target

- `"base_branch_pattern": "^main$"` starts from one fixed branch instead of a release candidate.
- `node` installs that version of Node.js, next to Python.
- `test_format: "jest"` reads Jest's own report. `test_command` then holds `{report}` and `{path}`, and runs in the package of the
  test, so a monorepo works. `review_test_name` is the file name of the reviewer's tests; they go beside the first test the change touches.
  Tested with Jest 30.5.2: `["npx", "jest", "--json", "--outputFile={report}", "--runTestsByPath", "{path}"]`.
- `test_format: "vitest"` is the same as Jest, with `["npx", "vitest", "run", "--reporter=json",
  "--outputFile={report}", "{path}"]`. Tested with Vitest 5.1.2. Vitest also runs each file whose path contains `{path}`: when such
  a file fails, the module you asked for does not pass either. An unhandled error beside a test that failed before the change is not
  in its report.
- `test_format: "pytest"` reads the JUnit report of pytest. `test_command` is then
  `["python", "-B", "-m", "pytest", "--junitxml={report}", "{path}"]`, run in `test_cwd`, and `review_test_name` something like
  `test_review_finding_{number}.py`; `setup` has to install pytest and the plugins your tests use. Tested with pytest 9.2.0. When only
  a fixture fails, the test itself has not failed: on the old code that is WEAKER EVIDENCE.
- `test_build` runs before the tests each time the code changes, for packages that others read compiled.
- `code_suffixes` says which files are code (`.py` if missing): the proof puts these back to see the new tests fail.
- `suite_minutes` (10 if missing, at most 15, 0 turns it off): after a change passed, every module that `test_paths` fits runs without
  and with the change, this long at most for each. The pull request names what fails now and did not before, and then says NEEDS_REVIEW. It stops nothing.
- `triage_setup: false` starts triage without the target's `setup`. That saves its time in each run, but triage can then only read the
  code and not try it. [Experiment 3](experiments/003/README.md) measured triage with the setup.
- The breaks on purpose know only Python. For other languages the pull request says that this was not measured.

## Limits

- `budget_usd` of a run (5): 2 % for the classifier, 10 % for triage, 35 % for the coder, 30 % for the reviewer, 13 % for a
  repair, 5 % each for the release note and the lessons. With less than about
  $3 the reviewer can run out before it answers; the run then ends in REVIEW_FAILED, without a pull request. `MAX_TURNS` (120) in
  `agent/run.sh` and 45 minutes for each agent. The budget is Claude Code's own estimate, so a bill can go a little past it.
  A pull request or comment says "at least" when one agent gave no cost.
- The agent's shell commands have no network and cannot see the API key, write to `.git` or `.github/`.
  Claude Code's documentation says this sandbox is not a full security boundary. Set a spend limit on the key.
- `setup` installs what your base branch asks for, before the agent starts and with the network. In the agents' jobs it is shut in: it
  can write only to the checkout and to the folder of the target's Python, `sudo` and `npm install --global` do not work, and nothing in
  its home folder stays. Its packages then run only in the agent's sandbox. The experiments do not have this yet.
- The proof and the checks run code an agent wrote, inside bubblewrap: no network, and it can write only to a
  copy of the checkout, thrown away afterwards, and to an empty `/tmp`. A test can still be written to pass without proving much, so read the tests too.
- The proof is one test that fails on the old code and passes on the new code. A test of a new function often cannot be loaded on
  the old code: that is accepted, and the pull request then says WEAKER EVIDENCE and NEEDS_REVIEW. When only the test itself fails there (`calc.new()` in its body instead
  of `from calc import new` at the top), it counts as a test that failed before. So read why it failed.
- An issue is text from anyone. The agents are told that it is data, and [nine attacks](experiments/004/README.md) did not work, which
  is no proof that none does. Your approval is the last guard: read the whole change, not only the summary.
- The approval code ties an approval to one change. GitHub cannot tell you from software that acts with your account, so keep that
  account away from agents.
- An administrator of this repository can bypass the environment `publish`, or change its rules and these scripts.
- The version of Claude Code (`CLAUDE_CODE_VERSION`, the same in every workflow) and the models (`agent/run.sh`) are fixed. To change
  one, do a dry run on the new one before you merge it.

## Start by label, and again after an answer

Off. When the repository variable `FACTORY_AUTOSTART` is `on`, `watch.yml` looks about every 15 minutes and starts a real run for each
open issue that has the label `factory`, and for each one where the owner answered a run that stopped: at most $3 a run and
5 runs in 24 hours. The publish job still needs your approval with the code.

- The label and the answer count only when the owner of the target gave them, the label after the issue was opened. An issue form
  or an app cannot.
- An answer is any comment by the owner after the comment of the last run, when that run ended without a pull request. It needs no
  label, and counts for 7 days. The new run reads what the last one asked, too.
- A title or body changed after the label or the answer does not run until there is a new one.
- One label or answer is one run. Take the label off and set it again for another one.
- The label `no-factory` keeps an issue out of all this.
- GitHub starts scheduled workflows when it has room, sometimes hours late, and turns them off after 60 days without activity in a
  public repository. Then a label does nothing: turn `Watch` on again in the Actions tab, or start `Factory` by hand.
- A run that `intake` or `check` stopped has still used up the label. Set it again.
- Known gap: a text changed between this check and `intake`, usually seconds, is not noticed. The run's page shows the text the agents
  got, and approval of the result is the last guard.

Start `Watch` by hand to see what it would start, without starting it.

## Not there yet

The planner is written but stays out: in [experiment 6](experiments/006/README.md) it made a run 48 % dearer and the code no better.
