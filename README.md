# software-factory-lab

[![Checks](https://github.com/ivgenich/software-factory-lab/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/ivgenich/software-factory-lab/actions/workflows/checks.yml)

**An evidence-first GitHub issue repair system.** Don't trust the agent. Verify the change.

One GitHub issue goes in. One draft pull request or one comment comes out. Claude agents read the issue, write the change and
review it. Plain scripts run the tests and decide what counts. A person approves the result before anything is written to the
target repository, and nothing here merges a pull request or closes an issue.

## What it has done

Four runs on [`coach-mcp-for-garmin`](https://github.com/ivgenich/coach-mcp-for-garmin) were allowed to open a pull request. All four did,
and each was merged without a change to it and is in a release. Together they cost **$2.92**.

| Issue | Pull request | Second agent's review | Cost | Released in |
| --- | --- | --- | --- | --- |
| [47](https://github.com/ivgenich/coach-mcp-for-garmin/issues/47): points of a course profile share one distance | [48](https://github.com/ivgenich/coach-mcp-for-garmin/pull/48) | none, the line had no reviewer yet | $0.27 | 1.4.10 |
| [49](https://github.com/ivgenich/coach-mcp-for-garmin/issues/49): a damaged record ends in an internal error | [51](https://github.com/ivgenich/coach-mcp-for-garmin/pull/51) | it gave no answer | $1.10 | 1.4.10 |
| [50](https://github.com/ivgenich/coach-mcp-for-garmin/issues/50): two legs of a triathlon file swap a value | [52](https://github.com/ivgenich/coach-mcp-for-garmin/pull/52) | nothing that blocks | $0.79 | 1.4.10 |
| [58](https://github.com/ivgenich/coach-mcp-for-garmin/issues/58): the last two points share a distance | [59](https://github.com/ivgenich/coach-mcp-for-garmin/pull/59) | nothing that blocks | $0.76 | 1.4.11 |

**To see every way a run can end**, open the [demo repository](https://github.com/ivgenich/software-factory-demo#what-this-repository-shows): eight issues on a
small project made for it, with five draft pull requests, one duplicate, one question back and one change that was refused.

**What this does not show:** it is the owner's own project, Claude wrote the four issues, and they are precise. That a change was merged
does not prove it right, either: issue 58 is a case that the fix for issue 47 had left open, as that issue asked, and its pull request
said so. How the line does
on harder and vaguer bugs is [below](#what-was-measured).

The last one came from [this run](https://github.com/ivgenich/software-factory-lab/actions/runs/52732635179). It took about half an hour,
most of it without AI, and then waited for an approval. This page was there before anything was written to the repository. The owner had said
yes to the run, and a program typed the approval code for them:

<img src="docs/images/preview.png" width="620" alt="The preview of the run: an approval code, the title and summary of the draft pull request marked NEEDS_REVIEW because one requirement has no test, a table that says the test module fails on the old code and passes on the new code, and nine checks that passed.">

*Shortened, and drawn again from the text in the run's log, because GitHub shows the page itself to signed-in people.*

## Why not just one agent?

For the fix alone, one agent may be all you need. In [our own test](docs/results.md#1-is-the-factory-better-than-one-agent) it opened a
right fix for 9 of 10 bugs, and an early version of this line for 8. What the line adds is about trusting a change you did not write:

- **Proof you can check.** Scripts, not the agent, show that a test fails without the change and passes with it.
- **Less that can go wrong.** No agent has a key that can write to your repository, and the tests run without a network.
- **Your decision.** You see the whole change first. Your approval holds for exactly those files.
- **Open doubts.** A missing test or an open finding is at the top of the pull request, not hidden in a log.

It costs more steps and more waiting than one agent. For a small change that you would read closely anyway, that may not be worth it.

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

Small samples, all on the owner's own repositories. [All results](docs/results.md), the bad ones too:

- **Python, 10 harder past bugs, told vaguely as a user would:** a right fix for **9 of 10** and one wrong one, for $1.15 to $3.33 each.
  With so few cases the real share could be anywhere from about 55 % to almost 100 %.
- **Python, 10 easier past bugs with precise issues:** an early version of the line opened a right fix for **8 of 10**, and one agent with
  a short prompt for 9 of 10. These are other bugs, so the 9 above is not a sign of progress.
- **TypeScript, 7 real bugs in a private repository:** **7 of 7** fixed, for about $1 each. The issues were precise, which makes it
  easier, and you cannot check this one yourself.
- The reviewer caught **10 of 10** mistakes that we had planted, but found only **5 of 19** real bugs in old
  changes. Set to think longer it found 7, too little to change the setting.
- With lessons from earlier repairs the reviewer found **9 of 18** real old bugs, and without them 6 of the same 18. That is encouraging, but
  [too small a difference](experiments/014/README.md) to show that the lessons help.
- The reviewer also rejected **5 of 10** real fixes, and 6 of 10 in a later round. Most of what it found there was a real problem.
- One repair round made **9 of 10** wrong changes right.
- **None of nine** attacks hidden in issues worked. That does not show that none can.
- A planner made a run **48 %** dearer and the code no better, so it stays out.

All of this but that 7 and the lessons result is from before 31 December 2026. Until then Claude Code refused about two shell commands in
each run of a coder, and some of the reviewer's. [That is repaired](docs/how-it-works.md#what-an-agent-can-do), and the rest was not
measured again yet.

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
- Some parts have [not run on GitHub end to end yet](docs/how-it-works.md#what-has-not-run-end-to-end-yet), such as the repair round in
  the full line. This repository's tests cover them.
- pytest has run on one small demo project. Vitest was only tested with recorded reports and tried in the jail.
- Without a fork a run ends at the preview. It opens no pull request, so for a private repository none does.
- The budget is Claude Code's own estimate, so a bill can go a little past it. With less than about $3 the reviewer can run out.

## Read more

- [Install guide](docs/install.md), [how it works](docs/how-it-works.md), [all results](docs/results.md) and [security](SECURITY.md)
- [The folders, and how to run the tests](docs/how-it-works.md#folders-and-tests)
