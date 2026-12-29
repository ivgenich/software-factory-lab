# Experiment 1: is the factory better than one agent?

Status: the pilot and the first round of 20 runs are done. The 60 runs of `full` are not planned: these bugs are too easy.

Ten past fixes of `coach-mcp-for-garmin` are played again. Each run gets the code from before the fix and an issue that
describes what a user sees. Two versions try it:

- `single`: Claude with a short "fix this issue" prompt (`agent/single.md`) and the repository's own rules. Every
  change it calls done counts as a pull request.
- `line`: the factory as it is: its own prompt, then the gate, the proof test and the repository's checks. Only a change
  that passes them counts as a pull request.

Model, effort, sandbox, tools, answer form and spending cap are the same.

## What counts as a right fix

The real fix's test modules, which the agent never sees, pass, and so does every other module in `ext/tests`. The gate
does not decide this. Each module runs in a process of its own.
`left_out` in `cases.json` names the modules that fail on the repository's own code of that day: `test_tool_errors.py` and,
in case 10, `test_key_mode.py` need other modules loaded first, and in case 9 `test_deep_config_matrix.py` was broken at that
commit. Case 4 still runs the redaction tests of `test_tool_errors.py`.

## Cases

`cases.json` names the commit before and the commit of each real fix. They were picked by hand from the small commits of
the `rc-*` branches that change code and tests: 4 small, 4 medium, 2 large. Left out: refactorings, changes of wording,
and fixes whose tests need a name nobody could guess from an issue. The issues in `issues/` were written for this
experiment; where a hidden test needs an exact text or name, the issue gives it.

Every pull request to this repository checks the cases without any AI: the hidden tests must fail before the real fix,
and everything must pass after it.

## Results

Pilot, 29 December 2026, [run 52502822614](https://github.com/ivgenich/software-factory-lab/actions/runs/52502822614):
3 of the 6 runs started, then the round stopped before its $6 limit. All 3 were right fixes.

| Case | Variant | Right fix opened | Turns | Cost |
| --- | --- | --- | --- | --- |
| 2 | single | yes | 33 | $1.53 |
| 2 | line | yes | 45 | $0.81 |
| 7 | single | yes | 31 | $1.43 |

It says nothing about which version is better. It did show that a run costs $1.26 on average, not the $0.35 of the
factory's first issue. So the cap for one run went from $2 to $3, and a round `first` with every case once per version
comes before the three repeats of `full`.

First round, 29 December 2026, [run 52507754749](https://github.com/ivgenich/software-factory-lab/actions/runs/52507754749),
every case once per version, $13.09 in all:

| Version | Right fix opened | Wrong fix opened | Right fix stopped | Cost | Per right fix |
| --- | --- | --- | --- | --- | --- |
| single | 9 | 1 | 0 | $7.24 | $0.80 |
| line | 8 | 1 | 1 | $5.85 | $0.73 |

- One pull request of difference in ten is chance. Nothing here says which version is better.
- Case 1 failed in both. Both kept `kind` as the first field, and the hidden test wants `red_flag_note` first. The issue asks
  for that, but also says "answers as it does for a new plan", where `kind` came first. So the case is partly to blame. The
  score stays as it was counted; the case needs a clearer issue before it is used again.
- Case 4: the line wrote a right fix and stopped it. Its proof ran `test_tool_errors.py`, which has a test that fails
  at that commit without any patch. The proof now leaves out failures that were there before the patch. These rows are from
  before that repair.
- Ivgeni predicted at least 9 of 10 for both: right for `single`, one short for `line`. Claude's 22 and 24 of 30 were too low
  for `single`.

## Limits

- Ten hand-picked cases from one repository, all from December 2026. Only big differences mean anything.
- The issues are clearer than most real ones, which favours every version alike.
- Tests that need Postgres are skipped, so a fix that forgets the Postgres store can count as right (case 6).
- The repository is public. The agent has no network and no git history, but a later model may have read the fixes.
- `single` gets the same answer form as the factory, so it can also stop and ask.
- Cost is Claude Code's own estimate.
