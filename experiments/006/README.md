# Experiment 6: does a plan help the coder?

Status: ready to run, no results yet.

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
