# Experiment 11: does a stricter reviewer find more old bugs?

Status: done, 30 December 2026.

**No. Both reviewers found a later bug in 2 of 6 changes.** The stricter one blocked 3 more changes, each for another problem that its test
shows. The rule set before the run counts only the later bugs, so the stricter definition is out again. The list of breaks stays.

In [experiment 9](../009/README.md) the reviewer found 3 of 13 bugs that were repaired later. In 3 more it saw the bug, but called it
outside the issue and wrote only a note. For this experiment it changed in three ways:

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

## Results

[Run 52778966450](https://github.com/ivgenich/software-factory-lab/actions/runs/52778966450) for cases 1 to 5 and
[run 52788112678](https://github.com/ivgenich/software-factory-lab/actions/runs/52788112678) for case 6, because the first run's stop had
refused it. Together $9.73.

| Case | The bug that was found later | Old reviewer | New reviewer |
| --- | --- | --- | --- |
| 1 | best efforts join reps across the recovery; a flat session loses its ascent of 0 m | no | no |
| 2 | a week partly older than the 90 days kept shows check-ins as not made | no | no |
| 3 | an export made while another account is signed in names the wrong account | no | no |
| 4 | laps that answer too late fail for good (one of three later bugs) | **yes**, by its test | **yes**, by its test |
| 5 | every start over stdio gets the text for a local install | **yes**, by its test | **yes**, by its test |
| 6 | a file read past its time is marked as nothing to store | seen, only a remark | seen, only a remark |

| | Old, predicted | Old | New, predicted | New |
| --- | --- | --- | --- | --- |
| Changes where it finds a later bug | 1 or 2 of 6 | 2 | 3 of 6 | 2 |
| Changes where it names one only in a note | 1 | 1 | 0 | 1 |
| Changes it rejects | | 2 | | 5 |
| Blocking findings that are not a real problem | 0 | 0 | 1 | 0 |
| Cost | $3.20 | $4.66 | $3.80 | $5.06 |

- **The 3 extra rejections were for real problems**, none of them the bug that was repaired later. The old reviewer named all three as well,
  as remarks. Claude judged this by reading, and knew which reviewer had written what.
- **The list of breaks led to two remarks** about lines that no test checks, and to no blocking finding.
- **In 7 of the 12 reviews the reviewer says that a command of its own was refused**, mostly the one that writes its test file. In case 6
  this happened to both reviewers, and both then left the right bug as a remark because they could not run it.

Corrected on 31 December 2026: this page said 4 of the 12, and that the sandbox did it. It was Claude Code's permission check, which our
settings left on. [The cause is repaired](../../docs/how-it-works.md#what-an-agent-can-do), and the numbers here are from before that.

Some problems that the reviewers named are still in the target today. The owner gets them in private, and the reviews are only encrypted
in the logs.

## What we do with it

Rule 2 of [prediction.md](prediction.md) applies: the new one found a later bug in no more changes than the old one.

- The new definition of `blocking` and the kinds of input to try are out again. `reviewer-new.md` keeps the text that was measured.
- The list of breaks stays, since it led to findings, though only remarks. That is a generous reading of the rule. It is made without AI.
- The rule did not foresee real problems that nobody had repaired yet. By that count the stricter reviewer did better, 3 against 0. We
  saw this after the run, so it is a reason for another measurement and not for changing the rule.

## Limits, known before the run

- Six changes of one repository, one review by each version. That can show a large difference and nothing smaller.
- Both changes to the reviewer are measured together. The findings may say which one helped, the numbers cannot.
- Case 4 has three later repairs, so it is easier to hit. Two of the repairs come from experiment 10, where the reviewer read other
  changes.
- Later repairs mostly come from the target's own reviews by Claude, so the list leans towards what a model can find.
