# software-factory-lab

One GitHub issue in, one draft pull request or one comment out. Claude agents (a classifier, triage, a coder, a
reviewer, and two that write the release note and the lessons) with plain scripts around them, started by hand. Its first real run turned
[an issue](https://github.com/ivgenich/coach-mcp-for-garmin/issues/47) into
[a draft pull request](https://github.com/ivgenich/coach-mcp-for-garmin/pull/48) for about $0.27, before there was a reviewer.

## How a run goes

| Job | What it does | Secret | Can write to the target |
| --- | --- | --- | --- |
| intake | Reads the issue, the owner's comments and what an earlier run asked, picks the open `rc-X.Y.Z` branch | none | no |
| classify | One question to a small model without tools: what kind of issue is this? A duplicate of an open issue ends the run with one comment, a reply that only says thanks ends it without one | Claude API key | no |
| triage | An agent without an edit tool looks whether there is something to do and whether it is clear. If not, the run ends with one comment | Claude API key | no |
| build | One agent writes a proof test and the fix; its changes become a patch | Claude API key | no |
| verify | Checks the patch, runs its tests on the old and the new code, then the linters. A change that passed is then broken on purpose, to see [what its tests do not notice](experiments/007/README.md); that is only information | none | no |
| review | A second agent tries to break a change that passed. It sees the issue and the change, not what the coder says. For each problem that must be repaired it writes a test | Claude API key | no |
| prove | Runs the reviewer's tests on the change: does each problem really [show up](experiments/008/README.md)? After a repair they run again | none | no |
| repair | Only when the reviewer showed a problem: the coder gets the findings once, and `verify` runs again | Claude API key | no |
| release-note | An agent that can only read files says in plain words what users will notice, or that they will notice nothing | Claude API key | no |
| lessons | Only when the reviewer showed a problem: an agent that can only read files proposes a rule or a test that would have caught it earlier | Claude API key | no |
| preview | Shows the pull request and the whole change on the run's page | none | no |
| publish | Waits for the owner's approval, checks that these are the files the preview showed and checks the patch again, then opens one draft pull request or writes one comment | GitHub App key | yes |
| propose-lessons | After publishing: puts the proposed lessons in a draft pull request to this repository | none | no, only here |

The reviewer cannot stop a change: when the repair does not pass, the first change goes into the pull request with the open
problems listed. [Experiment 2](experiments/002/README.md) says why. In [experiment 8](experiments/008/README.md) the repair made 9 of 10 wrong changes
right and broke none of the six right ones it got.

The kind also gives the issue its label (`bug`, `enhancement`, `question` or `duplicate`), after the same approval.

The classifier or triage without an answer does not stop a run.
[Experiment 3](experiments/003/README.md) measures triage, [experiment 5](experiments/005/README.md) the classifier.

The publish job runs no code the agents wrote. Nothing here merges or closes an issue.
A run that `intake` refuses (closed issue, no open rc branch, branch already there) only fails with the reason in its log.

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
- `targets/`: one `.json` (settings) and one `.md` (notes for the agent) for each target repository.
  To add a target, add the two files and its name to `options` in the workflow.
- `agent/`: the agent's instructions, its sandbox settings, the form of its answer, and `run.sh`.
- `factory/`: the scripts. Python's standard library only.
- `experiments/`: past fixes played again to measure what each station adds. Started by hand with the `Experiment`
  workflow, which has no key to any target.
- `tests/`: `python3 -B -m unittest discover -s tests`

## A private target

The logs, the preview and the artifacts of a run here are public. A private repository therefore runs the same jobs in its own
Actions, and nothing of it reaches this one. It needs its settings in `.factory/NAME.json` and `.factory/NAME.md` on its base branch,
its own secret `ANTHROPIC_API_KEY`, and this workflow:

```yaml
name: Software factory
on:
  workflow_dispatch:
    inputs:
      issue: {type: number, required: true}
      budget_usd: {type: number, default: 3}
permissions: {}
jobs:
  line:
    uses: ivgenich/software-factory-lab/.github/workflows/line.yml@COMMIT
    permissions: {contents: read, issues: read}
    with:
      target: NAME
      own_settings: true
      issue: ${{ inputs.issue }}
      budget_usd: ${{ inputs.budget_usd }}
    secrets:
      ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

It ends at the preview: it shows the pull request and opens none. No change may touch `.factory/` or `.github/`.

## Another kind of target

- `base_branch` names one fixed branch, instead of `base_branch_pattern` for release candidates.
- `node` installs that version of Node.js, next to Python.
- `test_format: "jest"` reads Jest's own report. `test_command` then holds `{report}` and `{path}`, and runs in the package of the
  test, so a monorepo works. `review_test_name` is the file name of the reviewer's tests; they go beside the first test the change touches.
- `test_build` runs before the tests each time the code changes, for packages that others read compiled.
- `code_suffixes` says which files are code (`.py` if missing): the proof puts these back to see the new tests fail.
- The breaks on purpose know only Python. For other languages the pull request says that this was not measured.

## Limits

- `budget_usd` of a run (5): 2 % for the classifier, 10 % for triage, 35 % for the coder, 30 % for the reviewer, 13 % for a
  repair, 5 % each for the release note and the lessons. With less than about
  $3 the reviewer can run out before it answers; the pull request then says that nobody reviewed it. `MAX_TURNS` (120) in
  `agent/run.sh` and 45 minutes for each agent. The budget is Claude Code's own estimate, so a bill can go a little past it.
- The agent's shell commands have no network and cannot see the API key, write to `.git` or `.github/`.
  Claude Code's documentation says this sandbox is not a full security boundary. Set a spend limit on the key.

## Start by label, and again after an answer

Off. When the repository variable `FACTORY_AUTOSTART` is `on`, `watch.yml` looks every 15 minutes and starts a real run for each
open issue that has the label `factory`, and for each one where the owner answered a run that stopped: at most $3 a run and
5 runs in 24 hours. The publish job still waits for approval.

- The label and the answer count only when the owner of the target gave them, the label after the issue was opened. An issue form
  or an app cannot.
- An answer is any comment by the owner after the comment of the last run, when that run ended without a pull request. It needs no
  label, and counts for 7 days. The new run reads what the last one asked, too.
- A title or body changed after the label or the answer does not run until there is a new one.
- One label or answer is one run. Take the label off and set it again for another one.
- The label `no-factory` keeps an issue out of all this.
- Known gap: a text changed in the seconds between this check and `intake` is not noticed. Approval of the result is the last guard.

Start `Watch` by hand to see what it would start, without starting it.

## To turn it on

1. Add the secret `ANTHROPIC_API_KEY`. That is enough for a dry run, which is the default: it prints the pull request
   and writes nothing.
2. For a real run: a GitHub App on the target repository only, with write access to contents, issues and pull requests.
   Environment `publish`: secret `FACTORY_APP_KEY`; variables `FACTORY_APP_ID`, `FACTORY_GIT_NAME`,
   `FACTORY_GIT_EMAIL` (a GitHub noreply address).
3. In the target: an open `rc-X.Y.Z` branch, and a line in its `AGENTS.md` that lets the publish job push
   `factory/issue-N` and open a draft pull request.

## Not there yet

The planner is written but stays out: in [experiment 6](experiments/006/README.md) it made a run 48 % dearer and the code no better.
