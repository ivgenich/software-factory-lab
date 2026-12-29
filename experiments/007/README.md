# Experiment 7: would the tests notice a mistake?

Status: done, 29 December 2026. The check stays in the line, as information only.

A proof test fails on the old code and passes on the new code. That does not say it would notice a mistake in the new code. So
`factory/mutate.py` makes small breaks in the changed lines, one at a time (`<` becomes `<=`, a call is removed, a condition is
turned round), and runs the proof again. A break that no test notices marks code the proof does not check. No AI runs.

It was tried on 23 changes: the 10 right and 10 wrong ones of [experiment 2](../002/README.md), and the three that the factory wrote itself
for the target's issues 47, 49 and 50 (`own` in `cases.json`).

## Results

[Run 52591350331](https://github.com/ivgenich/software-factory-lab/actions/runs/52591350331):

| Changes | Breaks tried | Not noticed | Changes with at least one not noticed | Longest |
| --- | --- | --- | --- | --- |
| 10 right | 90 | 17 | 6 | 207 s |
| 10 wrong | 71 | 10 | 4 | 158 s |
| 3 by the factory | 55 | 8 | 2 | 47 s |

- **It does not find wrong changes.** In none of the 10 wrong changes did a missed break sit on the planted mistake. Most of those
  mistakes are code that is missing, and what is missing cannot be broken. Finding them stays the reviewer's work.
- **It does find weak tests.** Claude read the 25 missed breaks of the right changes and the factory's own. 19 are behaviour that no
  test in the proof checks; 6 change nothing that matters, or it is not clear that they do.
- The most telling one is case 4. With one condition turned round, `redact_internal` answers `could not parse 'Dvorak…` instead of
  `could not parse '…'`: a private value stays in the log line, and every test of that module still passes. We ran both versions to see it.
- In the factory's own change for issue 50, three rules have no test in the proof: a leg without a timer time, a leg of unknown
  duration, and the 5 % limit on the leg itself.
- Four of the 19 are in case 6, in code for Postgres. Its tests are skipped here, so the proof really says nothing about it.

## Against the prediction

| | Predicted | First version | This version |
| --- | --- | --- | --- |
| Wrong changes with a missed break on the mistake | 3 | 0 | 0 |
| Right changes with a missed break | 7 | 6 | 6 |
| Missed breaks in the middle right change | 2 or 3 | 1.5 | 1.5 |

The rule in `prediction.md` was tested on the first version, which ran on Claude's own machine: the middle right change had 1.5 missed
breaks (limit 5), the longest took 216 seconds (limit 10 minutes), and 20 of 30 missed breaks were real holes (at least half). So the
check stays.

After that run it changed in two ways, so the table above is not a blind test of the second version: `return False` is no longer broken
into `return None`, which was noise, and the table shows whole lines of code.

## Limits

- One person's reading, Claude's, decides what is a real hole. The proof is only the test modules of the change: another module of the
  target may check the same thing.
- At most 24 breaks and 10 minutes for one change. Every changed line gets one break before any line gets two.
- 23 changes of one repository.
- Nobody has measured yet whether an owner reads the list, or whether the reviewer does better with it.
