# Experiment 11: does a stricter reviewer find more old bugs?

Status: prepared, not run. It costs money, so it waits for the owner's yes.

In [experiment 9](../009/README.md) the reviewer found 3 of 13 bugs that were repaired later. In 3 more it saw the bug, but called it
outside the issue and wrote only a note. Since then it has changed in three ways:

- **What blocks.** Wrong behaviour in code that the change adds or rewrites blocks, also for an input the issue does not name.
- **What it tries.** For each function it goes through kinds of input that authors forget.
- **Where it looks first.** It gets the breaks of the changed lines that the change's own tests did not notice
  ([experiment 7](../007/README.md)), found in at most about two minutes by `factory/gaps.py`.

The first two were written after reading what it missed in experiment 9. So those 13 changes cannot measure them, and this experiment has
six others. Each gets one review by the old reviewer (`reviewer-old.md`, no list) and one by the new one.

## Which changes

The way of experiment 9: small repairs of the target that change code and a test, and the change that last wrote the repaired lines. Kept
were changes that experiments 2 and 9 had not reviewed, with at most 750 lines and 16 files, where a test showed the wrong behaviour on
the old change without needing something that the repair added. Two were left out: one whose message says that the later "bug" is
intended, and one whose bug shows only with packages that the reviewer's machine does not have. The list was final before any review.

## Tried for free: the list of breaks

`factory/gaps.py` ran on 22 old changes of the target, without any AI: the 13 of experiment 9, the 6 of this one, and 3 that were
candidates for it. On Claude's machine, half of them took less than a minute and the longest 155 seconds.

- 13 of the 22 got a list, with 31 breaks in all. The others have tests that notice every break in the time there is, or none that could
  be tried.
- In at most 2 of the 22 a break sits on a line that the later repair changed, and in neither does the break itself show the bug.

So the list says where tests are weak. It is not expected to find many bugs, as experiment 7 already said. Most of any gain should come
from the new definition of what blocks.

## Limits, known before the run

- Six changes of one repository, one review by each version. That can show a large difference and nothing smaller.
- Both changes to the reviewer are measured together. The findings may say which one helped, the numbers cannot.
- Case 4 has three later repairs, so it is easier to hit. Two of the repairs come from experiment 10, where the reviewer read other
  changes.
- Later repairs mostly come from the target's own reviews by Claude, so the list leans towards what a model can find.
