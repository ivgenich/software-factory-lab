# Experiment 2: does a reviewer catch wrong changes?

Status: ready to run, no results yet.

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

## Limits

- The mistakes are made up. They are the kind an agent makes (half a fix, a forgotten case), but real ones can look different.
- Half of the changes are wrong. In experiment 1 it was 1 in 10, so in real use false alarms weigh more than here.
- The right and wrong changes differ in one place only, and both have the real fix's comments and docs. A doc that promises
  more than the code does is a hint the reviewer may use, as it could in real life.
- One review of each change: a second run could go the other way.
