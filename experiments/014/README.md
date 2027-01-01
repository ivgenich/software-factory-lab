# Experiment 14: do lessons from earlier bugs help to find later ones?

Status: done, 1 January 2027. With lessons the reviewer found 9 of 18, and the same reviews without lessons found 6. By the rules set before,
no gain is shown: 5 or fewer without lessons would have been a sign of one.

The line can [learn lessons](../../docs/how-it-works.md#release-note-and-lessons) from bugs that show up after a merge. Do they help? Here
the target's history is played again in order of time. The 19 old changes of [experiment 12](../012/README.md) each had a bug that was
repaired later.

1. For each repair, in order of time, the lessons agent gets the old change and the repair's commit message as the owner's words, and
   proposes lessons. It sees the lessons before it. All are taken, nobody picks.
2. The reviewer then reads the old changes once more, each with only the lessons from bugs that were repaired before that change was made.

The first change in time, case 13, has no lessons before it, so 18 are reviewed. The settings are those of the line on that day: medium
effort, but no list of untested breaks, as in the reviews it is compared with. `cases.json` has the times.

**Written before the reviews:** the lessons cost more than expected, about $0.19 for each repair, so their round stopped after 12 of 21
repairs, at $2.30 ([run 53034864488](https://github.com/ivgenich/software-factory-lab/actions/runs/53034864488)). Two of the 12 agents reached
their limit of $0.25 and gave nothing. The 9 repairs that are missing matter only for cases 1, 2 and 3, which get the same 14 lessons. The
lessons are in `lessons.json`, unchanged. What was left of the money went to the reviews.

The reviewer is measured and not the coder, because the coder was right in [9 of 10](../010/README.md) already. That leaves no room to see a gain.

## Results

[Run 53036716727](https://github.com/ivgenich/software-factory-lab/actions/runs/53036716727), on commit `2c946c60`. All 18 reviews gave an answer,
and no command was refused.

| Of 18 changes | Medium, no lessons | High, no lessons | Predicted | Medium, with lessons |
| --- | --- | --- | --- | --- |
| It finds a later bug | 5 | 7 | 7 | **9** |
| Blocking findings that are not a real problem | 0 | 0 | 1 | 0 |

- In 7 of the 9 the finding's own test settles it: it fails on the old change and right before the later repair, and passes after it. In 2 Claude
  read the finding and judged it to be the same bug. In one of these the test stands in for a function that the repair changed, so it
  cannot pass; in the other it asks for more than the repair did. By tests alone it is 7.
- It rejected 11 changes, with 14 blocking findings. Each has a test that fails on the change, and Claude judged each to be a real problem.
- **A review cost $0.48.** It was $0.61 before, on all 19 changes. That it became cheaper is no effect we can explain, and may be chance.
- In all $10.97: $2.30 for 14 lessons and $8.67 for the reviews.

Which case went which way will follow here, as in experiment 12.

### The same reviews without lessons

[Run 53115574587](https://github.com/ivgenich/software-factory-lab/actions/runs/53115574587), one day later, on commit `5055fbd1`. The first
version of this experiment had no group without lessons. The owner then approved one. Its prediction and rules were written after the result
above and before this round.

| Of 18 changes | With lessons | Predicted without | Without lessons |
| --- | --- | --- | --- |
| It finds a later bug | 9 | 7 | **6** |
| The same, by the findings' own tests alone | 7 | | 6 |
| Changes it rejected | 11 | | 8 |
| Blocking findings | 14 | | 12 |
| Blocking findings that are not a real problem | 0 | 0 | 0 |
| Cost | $8.67 | $9 | $7.87 |

- All 6 were also found with lessons. The 3 more came only with lessons, and none was found only without.
- **That can be chance.** If lessons do nothing and three changes come out differently, all three fall on the same side one time in four.
- All 18 gave an answer. One command in one review was refused.

## What we do with it

Rule 2 of [prediction.md](prediction.md) applies both times: no gain shown. Lessons stay as they are: the owner accepts each one, and the
automatic start stays a switch that is off. No third round follows.

**The result leans towards lessons and does not prove them.** 6 is one above the line that was drawn before. Nothing speaks against lessons
either: no needless finding, no bug lost, and about $0.04 more for a review.

## Limits

- One review of each change on each side. A difference of two or three can be chance.
- The two sides ran one day apart, and the rule for the second was written when the first result was known.
- The older reviews in the first table are not a fair comparison: at medium effort Claude Code still refused some commands.
- Claude graded both sides and knew which was which. Two of the 9 rest on its reading, none of the 6.
- A commit message says more than an owner would write in a comment.
- Bugs were often repaired within days of each other, so a lesson and a later bug can be alike.
- This says nothing about what lessons do for the coder.
