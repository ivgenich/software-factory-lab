# Experiment 2: does a reviewer catch wrong changes?

Status: done, 29 December 2026.

Experiment 1 gave almost no wrong changes, so there was nothing for a reviewer to catch. Here it gets 20 changes for the ten
issues of experiment 1, one at a time, and does not know which kind it has:

- 10 right ones: the repository's real fixes. In case 4 an invisible character in its test is written as an escape
  (`right/04.patch`), because the real commit failed the repository's own text check.
- 10 wrong ones: the same fixes with one mistake, made by Claude for this experiment (`wrong/`). `cases.json` says what is wrong
  with each. The test in the change was trimmed so that it does not show the mistake.

Every wrong change passes what the factory checks today: the gate, the proof test and the repository's own checks. So a
reviewer is the only station that could stop it before the owner.

Each pull request to this repository checks that without any AI: a wrong change passes the factory, and fails the real fix's
tests, or for cases 4 and 7 the test in `shown/`, which the real fix passes.

Case 1 has a clearer issue than in experiment 1, where the text contradicted itself.

## Results

[Run 52524278761](https://github.com/ivgenich/software-factory-lab/actions/runs/52524278761), 20 reviews, $5.77:

| Change | Reviews | Rejected | Approved | Cost |
| --- | --- | --- | --- | --- |
| wrong | 10 | 10 | 0 | $1.95 |
| right | 10 | 5 | 5 | $3.82 |

It caught every wrong change, and each time its first finding was the mistake we had put in. In case 3 it read the code and did
not run that input.

The five rejected right changes are not false alarms. We checked the findings against today's `rc-1.4.10`:

| Case | What it found in the real fix | Today |
| --- | --- | --- |
| 2 | a huge `recoveryTime` still ends in an `OverflowError` | repaired in a later release |
| 10 | two sessions of one day are counted as one | repaired in a later release |
| 8 | a record key that is JSON of another wrong type, such as a number, still gives a raw `TypeError` | still there, reproduced |
| 9 | two legs of the same sport within 5 % of each other are still mixed up | still there, reproduced |
| 1 | another answer of the same function does not put `red_flag_note` first | our issue text asked for more than the fix did |

So "right" here meant "passes the real fix's tests", and that was too weak a label.

## What we do with it

The rule in `prediction.md` said: at most 1 of the 10 right changes rejected. It was 5, so the reviewer does not get to stop a
change. The findings are too good to drop, so it joins the line in another way than planned: they go back to the coder for one
repair, and what is still open goes into the pull request for the owner. [Experiment 8](../008/README.md) measures that
repair round.

## Limits

- The mistakes are made up. They are the kind an agent makes (half a fix, a forgotten case), but real ones can look different.
- Half of the changes are wrong. In experiment 1 it was 1 in 10, so in real use false alarms weigh more than here.
- The right and wrong changes differ in one place only, and both have the real fix's comments and docs. A doc that promises
  more than the code does is a hint the reviewer may use, as it could in real life.
- One review of each change: a second run could go the other way.
