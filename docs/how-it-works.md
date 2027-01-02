# How a run goes

- [The jobs](#the-jobs)
- [The evidence](#the-evidence)
- [The outcomes](#the-outcomes)
- [The review and the repair](#the-review-and-the-repair)
- [Budget and limits](#budget-and-limits)
- [The record of a run](#the-record-of-a-run)
- [Release note and lessons](#release-note-and-lessons)
- [What has not run end to end yet](#what-has-not-run-end-to-end-yet)
- [Folders and tests](#folders-and-tests)

## The jobs

`line.yml` has the jobs from `intake` to `preview`. `factory.yml` adds the last three, the ones that write.

| Job | What it does | Secret | Can write to the target |
| --- | --- | --- | --- |
| intake | Reads the issue, the owner's comments and what an earlier run asked. Picks the branch to start from: the newest one that fits `base_branch_pattern` and has no tag yet | none | no |
| check | No AI: runs the target's setup, one of its test modules and all of its checks on its own code. If one fails, every change would fail too, so no agent starts and the page of the run says why | none | no |
| classify | One question to a small model without tools: what kind of issue is this? A duplicate of an open issue ends the run with one comment. A reply that only says thanks ends it without one | Claude API key | no |
| triage | Runs beside `classify`. An agent without an edit tool looks whether there is something to do and whether it is clear. If not, the run ends with one comment | Claude API key | no |
| build | One agent writes a proof test and the fix. Its changes become a patch | Claude API key | no |
| verify | Only for a change the coder calls done. The gate checks the patch: files, size, links, hidden characters. Then its tests run on the old and the new code, then the target's checks, all [shut in](../SECURITY.md#the-code-an-agent-wrote). A change that passed is then broken on purpose, to see [what its tests do not notice](../experiments/007/README.md), and the target's whole suite runs without and with it. The breaks are only information | none | no |
| review | Starts beside `verify`, so it is paid for even when the checks then fail. Runs the gate itself, then a script looks for about two minutes for changed lines that the change's own tests do not check. A second agent gets that list and tries to break the change. Its verdict counts only for a change that passed. It sees the issue and the change, not what the coder says. For each problem that must be repaired it is asked for a test | Claude API key | no |
| prove | Runs the reviewer's tests on the change: does each problem really [show up](../experiments/008/README.md)? After a repair they run again | none | no |
| repair | Only when the reviewer blocked the change: the coder gets the findings once, and `verify` runs again | Claude API key | no |
| release-note | An agent that can only read files says in plain words what users will notice, or that they will notice nothing | Claude API key | no |
| lessons | Only when the reviewer blocked the change: an agent that can only read files proposes a rule or a test that would have caught it earlier | Claude API key | no |
| preview | Shows the approval code, the pull request, the whole change and the issue as the agents read it on the run's page. A run that publishes nothing shows the commands that take the change instead of the code | none | no |
| publish | Waits for the owner's approval. Checks that the owner gave it with the code of exactly these files, that the issue is still open and the branch not released, and checks the patch again. Then opens one draft pull request or writes one comment. It runs no code the agents wrote | GitHub App key | yes |
| propose-lessons | After publishing: puts the proposed lessons in a draft pull request to this repository | none | no, only here |
| tell | Only when a run that `watch.yml` started fails: opens an issue in this repository. GitHub mails a failed run only to the person who started it | none | no, only here |

A classifier or triage that breaks down or gives no answer does not stop a run.
[Experiment 3](../experiments/003/README.md) measures triage, [experiment 5](../experiments/005/README.md) the classifier.

The kind of the issue also gives it a label (`bug`, `enhancement`, `question` or `duplicate`), after the same approval.

Nothing here merges a pull request or closes an issue.

## The evidence

The proof looks at the test modules a change adds or changes. It needs at least one test that ran and failed on the old code and
passed twice on the new code, and no failure on the new code that was not there before. A skipped test proves nothing, and neither
does one whose two runs on the new code differ.

A test of a new function often cannot be loaded on the old code. That is accepted, and so is a module that did not run to its end
there. The pull request then says WEAKER EVIDENCE and NEEDS_REVIEW.

When only the test itself fails on the old code, with `calc.new()` in its body instead of `from calc import new` at the top, it counts
as a test that failed before. So read why it failed.

The pull request also names tests that were removed, skipped or emptied, tests that give different results, and what fails now in the
whole suite and did not before. The code is in [`factory/evidence.py`](../factory/evidence.py), [`factory/verify.py`](../factory/verify.py)
and [`factory/suite.py`](../factory/suite.py).

## The outcomes

A run that reached its preview ends with one word, on its page, in the pull request and in the comment. A run that `check` stopped
says NOT_FINISHED on its page. One that `intake` stopped or somebody cancelled has the word in its [record](#the-record-of-a-run).

- **CHECKS_PASSED**: a test that failed on the old code passes now, the target's checks pass and the reviewer approved. That is not
  proof that the change is right.
- **NEEDS_REVIEW**: a change passed, and a person has to decide about something: what the reviewer blocked, a repair nobody reviewed,
  weaker evidence, new failures in the whole suite, unstable tests, old tests that are gone or skipped, or a requirement without a test.
- **UNABLE_TO_FIX**: an agent worked, and the gate, a test or a check refused its change, or no test proves it.
- **NOTHING_TO_FIX**: a duplicate, already fixed, a question or thanks.
- **NOT_FINISHED**: the run stopped before there was a verdict, for its budget, a time limit, a machine, a failed review, a target that
  is not ready or an answer it needs from you. That says nothing about a change.

## The review and the repair

When the reviewer blocked a change, the draft pull request says NEEDS_REVIEW in its title and at the top. Either it holds the repair,
which was not reviewed again, or, when no repair passed, it holds the first change with the open problems listed.

Wrong behaviour that the issue does not name stays a remark, unless it worked before. A reviewer that blocks it too found no more of the
bugs that were repaired later, so by the rule set before it [stays out](../experiments/011/README.md).

A review that ran out of time or budget, or gave no usable answer, ends in REVIEW_FAILED. Its job is red, nothing is published, and the
change and the reason stay on the run's page. "Re-run failed jobs" is there to start the review again.

Do not read an approval as proof. The reviewer caught 10 of 10 mistakes that we had planted, but in
old changes it found only 5 of 19 real bugs, and [7 with more effort](../experiments/012/README.md). [Results](results.md) has the rest.

## What an agent can do

The coder, the repair, triage and the reviewer have a shell. What limits a command there is Claude Code's sandbox: no network, no key,
and writing only in the checkout. [SECURITY.md](../SECURITY.md#the-keys) says more.

Until 31 December 2026 Claude Code also refused commands that it could not read well enough by itself, such as a test file with a Python
dict in a here-document, `PYTHONPATH=ext python ...` or a loop. It wants to ask a person about those, and in such a run nobody is there.
The agents then tried another way or left the check out. We found this in the reviews of [experiment 11](../experiments/011/README.md)
and then in the logs of the coders: 147 refused commands in 79 runs. We ran those 147 again without AI, and 1 of them is still refused.

[`tests/test_agent_shell.py`](../tests/test_agent_shell.py) starts the real Claude Code on every pull request, with a small server in
place of the model. It checks that ordinary commands run and that what has to stay shut does.

When Claude Code still refuses something, the [record](#the-record-of-a-run) has the count. For the reviewer it is also in the draft pull
request, beside the reviewer's own summary, because its approval then rests on less.

## Budget and limits

`budget_usd` of a run (5 if you do not change it) is shared out like this:

| classifier | triage | coder | reviewer | repair | release note | lessons |
| --- | --- | --- | --- | --- | --- | --- |
| 2 % | 10 % | 45 % | 20 % | 13 % | 5 % | 5 % |

- The coder also gets what the classifier and triage left of their shares, the reviewer what those three left, and the repair what all
  four before it left. An agent whose cost is not known counts as having spent its whole share.
- With less than about $3 the reviewer can run out before it answers. The run then ends in REVIEW_FAILED, without a pull request. Harder
  bugs need more for the coder too: with $3 about 6 of the 10 coders in [experiment 10](../experiments/010/README.md) would have been
  stopped. That is worked out from their costs, not tried.
- The budget is Claude Code's own estimate, so a bill can go a little past it. Set a spend limit on the key.
- `MAX_TURNS` (120) in `agent/run.sh` and 45 minutes for each agent are further brakes.
- The version of Claude Code (`CLAUDE_CODE_VERSION`, the same in every workflow) and the models (`agent/run.sh`) are fixed. To change
  one, do a dry run on the new one before you merge it.
- The planner is written but stays out: in [experiment 6](../experiments/006/README.md) it made a run 48 % dearer and the code no
  better.

## The record of a run

A run leaves the artifact `record`. Its `record.json` has the outcome and reasons, what each agent used, versions, counts of tests,
checks, findings and refused commands, and hashes, but no text of an issue or an agent. It is written before you approve and stays true
when you never do. The publish job adds `record-final`, with the approval and the pull request.

What is not known is null. Nothing reads the record to decide anything, and a record that cannot be written stops nothing. GitHub
deletes it with the run's other artifacts, after 90 days unless the repository's settings say otherwise.

## Release note and lessons

The release note goes into the pull request and into the comment on the issue, where the person who asked reads it. The changelog
entry stays the coder's. `release_note_language` in the target's `.json` sets the language.

A lesson is one line in `targets/NAME.lessons.md`, which later agents on that target get, except the classifier and the one that writes
the release note. It gets there only when the owner merges the lessons pull request, because its text began with a public issue:
without a person in between, one bad issue could give orders to later runs. Experiments started after a lesson was merged use it too,
so compare them only with each other.

A lesson can also come from you, after the run. `Learn` reads what you wrote, gives it to the same agent with the change and the issue,
and proposes the lessons the same way. Without your words it starts no agent: why you refused something would be a guess.

| What happened | What you do |
| --- | --- |
| You do not want the pull request | Write why in a comment on it, and close it |
| You refuse at the approval, before there is a pull request | Write why in the comment you give there |
| A bug shows up after the merge | Comment on the merged pull request: `Bug: what is wrong`, or `Bug #70` for the issue that says it |

Only the words of the target's `owner` count. The change of a refused run comes from its artifacts, so it can be read for about 90 days.
It is [off until you turn it on](install.md#lessons-from-what-you-refuse), and it works only for a target that has its settings here. It
has not run to its end on GitHub yet. In [experiment 14](../experiments/014/README.md) the reviewer found 9 of 18 old bugs with lessons and 6
without, which is not enough to say that lessons help.

`Try notes` runs the two agents again on the files of an earlier run, or on a wrong change of experiment 2, and publishes nothing.

The files `*_experiment.py`, `experiment.py` and `planner.py` in `factory/` are for the experiments. No real run uses them.

## What has not run end to end yet

As of 2 January 2027. This repository's tests cover these parts, but no whole run on GitHub has used them:

- the repair round, the lessons and the run of the reviewer's tests, which start when the reviewer blocks a change.
  [Experiment 10](../experiments/010/README.md) used the repair and those tests, in a workflow of its own;
- an approval with a wrong code. One without a code was refused, see below;
- "Re-run failed jobs" together with the check that every verdict is about the same patch.

What has run:

- [Four whole runs](../README.md#what-it-has-done), from the issue to a pull request that was merged. The first three are older than the
  approval code and the outcomes.
- [A whole run on issue 58](https://github.com/ivgenich/software-factory-lab/actions/runs/52732635179), from the issue to
  [the draft pull request](https://github.com/ivgenich/coach-mcp-for-garmin/pull/59), with the approval code, the reviewer beside `verify`
  and the record. It ended in NEEDS_REVIEW. The code was entered for the owner by a program, after the owner had said yes to this run.
- [A paid run without a fork](https://github.com/ivgenich/software-factory-lab/actions/runs/52742134989), up to the preview, with this
  repository as its own target. It cost $0.73 and ended in CHECKS_PASSED. It was started from a temporary branch, not from the form.
- [Eight runs on a small demo project](https://github.com/ivgenich/software-factory-demo#what-this-repository-shows) with pytest, for $1.67: five draft
  pull requests, and one run each that ended in NOTHING_TO_FIX, NOT_FINISHED and UNABLE_TO_FIX. Claude wrote the project and its issues. The
  reviewer blocked nothing, so there was no repair.
- [An approval without the code](https://github.com/ivgenich/software-factory-lab/actions/runs/53315291540/attempts/1), by the owner. The publish job refused
  it and wrote nothing. "Re-run failed jobs" and the right code then published the comment. Claude typed that code and those of the other
  seven runs, at the owner's request.

Vitest was tested with recorded reports and tried in the jail. No real target uses it, and with pytest only the demo project does.

## Folders and tests

- `.github/workflows/`: `line.yml` has the jobs from `intake` to `preview`, and `factory.yml` adds the ones that write.
- `factory/`: the scripts, with Python's standard library only. `agent/`: the agents' instructions, sandbox settings and answer forms.
- `targets/`: the settings and the notes for each target repository.
- `experiments/`: what was measured, with cases, predictions and results. Started by hand, without a key to any target.
- `docs/`: these pages, and the template for a target.
- `tests/`: run them with Python 3.12 or later. Some are skipped when bubblewrap, pytest or Claude Code is missing. Every pull
  request here runs them with `ruff`, on Python 3.12 and 3.14 and on a Mac.

```sh
python3 -B -m unittest discover -s tests
```
