# software-factory-lab

**An evidence-first GitHub issue repair system.** Don't trust the agent. Verify the change.

One GitHub issue goes in. One draft pull request or one comment comes out. Claude agents read the issue, write the change and
review it. Plain scripts run the tests and decide what counts. A person approves the result before anything is written to the
target repository, and nothing here merges a pull request or closes an issue.

**A real example:** [this issue](https://github.com/ivgenich/coach-mcp-for-garmin/issues/47) became
[this draft pull request](https://github.com/ivgenich/coach-mcp-for-garmin/pull/48) in
[this run](https://github.com/ivgenich/software-factory-lab/actions/runs/52493861147), for about $0.27. That was before there was a
reviewer. A later dry run with the reviewer, on another issue,
[cost $0.74](https://github.com/ivgenich/software-factory-lab/actions/runs/52593765122).

## The line

```mermaid
flowchart LR
  issue([issue]) --> intake --> check --> sort["classify, triage"] --> build
  build --> verify --> preview
  build --> review --> preview
  verify & review -. "a problem was found" .-> repair["prove, repair, verify again"] -.-> preview
  preview --> approval{{"your approval"}} --> publish([draft pull request or comment])
```

- **intake, check**: read the issue, then run the target's own tests and checks. If they do not work, no agent starts.
- **classify, triage**: is there something to do, and is it clear?
- **build**: one agent writes a test and the fix.
- **verify**: scripts run the test on the old and the new code, then the target's checks. No AI, no key, no network for the tests.
- **review**: a second agent tries to break the change. A script runs its tests, and the coder gets one try to repair.
- **preview, publish**: you see the whole change with a code, and approve it with that code.

[How it works](docs/how-it-works.md) has every job, the budget and the record of a run.

## What "evidence" means here

At least one test **fails on the old code and passes twice on the new code**. Scripts check this, not the agent that wrote the
test. When the new tests could not be loaded or did not end on the old code, the pull request says WEAKER EVIDENCE. A skipped test
or one that changes its result proves nothing. Even good evidence shows that a test notices the change, not that the change is right.

## How a run ends

| Outcome | What it means |
| --- | --- |
| `CHECKS_PASSED` | A test that failed before passes now, the target's checks pass and the reviewer found nothing that blocks |
| `NEEDS_REVIEW` | A change passed the checks, but a person has to decide about something, such as weaker evidence or an open finding |
| `UNABLE_TO_FIX` | An agent made a change, and the gate, a test or a check refused it |
| `NOTHING_TO_FIX` | The issue is a duplicate, already fixed, a question or thanks |
| `NOT_FINISHED` | The run stopped before a verdict, for example for its budget. This says nothing about a change |

The first two lead to a draft pull request. None of them says that a change is right.

## What was measured

All of it on the owner's own repository, with small samples. [All results](docs/results.md), the bad ones too:

- The line opened a right fix for **8 of 10** past bugs. One agent with a short prompt did it for 9 of 10.
- The reviewer caught **10 of 10** mistakes that we had planted, but found only **3 of 13** real bugs in old changes.
- It also rejected **5 of 10** real fixes, and 6 of 10 in a later round. Most of what it found there was a real problem.
- One repair round made **9 of 10** wrong changes right.
- **None of nine** attacks hidden in issues worked. That does not show that none can.
- A planner made a run **48 %** dearer and the code no better, so it stays out.

## Quick start

1. Add [one workflow file](docs/install.md#a-first-run-that-ends-at-a-preview) to your repository.
2. Start it from the Actions tab. It works out how your project is installed and tested, tries that, and puts the settings on a branch
   for you to read and merge. No AI and no key.
3. Add the secret `ANTHROPIC_API_KEY`, and set a spend limit on that key.
4. Start it with an issue number. You see the pull request it would open; nothing is written to your repository.

To let it open pull requests, fork this repository and give it a GitHub App.

The [install guide](docs/install.md) has the details, what your repository needs, and the settings for unittest, pytest, Jest and Vitest.

## Limits

- Read the whole change and its tests before you approve. An issue is text from anyone and can mislead an agent, a test can prove
  little, and a test written to deceive can forge its own result. [SECURITY.md](SECURITY.md) says what is protected and what is not.
- These parts are covered by this repository's tests but **have not run on GitHub end to end yet**: the approval code, the five
  outcomes, `record.json`, "Re-run failed jobs" with the new checks, and the reviewer beside `verify`.
- pytest and Vitest were tested with recorded reports and tried in the jail. No real target uses them yet.
- Without a fork a run ends at the preview. It opens no pull request, so for a private repository none does.
- The budget is Claude Code's own estimate, so a bill can go a little past it. With less than about $3 the reviewer can run out.

## Folders and tests

- `.github/workflows/`: `line.yml` has the jobs from `intake` to `preview`, and `factory.yml` adds the ones that write.
- `factory/`: the scripts, with Python's standard library only. `agent/`: the agents' instructions, sandbox settings and answer forms.
- `targets/`: the settings and the notes for each target repository.
- `experiments/`: what was measured, with cases, predictions and results. Started by hand, without a key to any target.
- `docs/`: [install](docs/install.md), [how it works](docs/how-it-works.md), [results](docs/results.md), and the template for a target.
- `tests/`: run them with Python 3.12 or later. Some are skipped when bubblewrap or pytest is missing. Every pull request here
  runs them, with `ruff`.

```sh
python3 -B -m unittest discover -s tests
```
