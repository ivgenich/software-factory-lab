# Experiment 6: does a plan help the coder?

Status: done on 29 December 2026 ([run](https://github.com/ivgenich/software-factory-lab/actions/runs/52564603032)), 12 runs, $19.12.
**The planner does not join the line.**

| | Right fix opened | Wrong fix opened | Right fix stopped | No fix | Cost of a run |
| --- | --- | --- | --- | --- | --- |
| The coder alone | 3 of 6 | 2 | 1 | 0 | $1.28 |
| With the planner | 4 of 6 | 1 | 0 | 1 | $1.90 |

The [prediction](prediction.md) was 3 and 4, at 25 % more money; it was 48 % more. The rule written before the runs asked for at least two
more right fixes.

- **The code was right in the same four cases** (1, 2, 4 and 5) with and without a plan. The one extra pull request is case 4: the gate
  stopped the coder's right fix. The report does not keep the gate's reason; most likely it was the limit of 10 files, as the coder
  touched 10 before the changelog and the docs. The planner had counted the files and wrote "do not add an eleventh".
- **Case 3 is our mistake.** The issue asks for a new message for every tool, and a test of the project expects the old one for
  `workout_id`. Both versions did what the issue says and failed on that test. Counted as right, the result is 4 and 5: the same decision.
- **Case 6 was too big for the planner's $1.** It ended without a plan, and the coder then ran out of its $1.92 as well. The coder alone
  finished within $1.99, with a wrong fix.
- The plans themselves were good: exact files, and proofs with numbers taken from running today's code. The coder finds the same by itself.

Next time a plan is worth a try is for work that does not fit in one pull request, where it can split the task.

The cases of experiment 1 were too easy to tell two versions apart. These six are past fixes with three to five separate demands, or
with one rule that sits in many places: what a coder forgets half of.

- `line`: the coder as it is, with the issue.
- `planned`: first `agent/planner.md`, which cannot edit, reads the code and writes tasks, each with its files and a proof. Then the same
  coder gets the issue and that plan, in a fresh checkout. When the planner has questions, the run ends there.

Both may spend $3 a run in all, the plan included. A right fix is what it was in [experiment 1](../001/README.md): the real fix's test
modules, which no agent sees, and all the others pass. The issues were written by Claude from the real fixes; where a hidden test needs an
exact name or text, the issue gives it. Claude had read the fixes, so the issues may be clearer than real ones.

`left_out` in `cases.json` names modules that fail on the repository's own code of that day, before and after the real fix.

## Limits

One run for each case and version: a difference of one fix is chance. One repository, one model.
