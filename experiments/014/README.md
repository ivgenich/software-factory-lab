# Experiment 14: do lessons from earlier bugs help to find later ones?

Status: planned, 31 December 2026.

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

## Limits, known before the run

- **There is no group without lessons on the same day.** The owner chose the cheaper version. The comparison is with old reviews of the
  same changes: 5 of 18 at medium effort, when Claude Code still refused some commands, and 7 of 18 at high effort after that was repaired.
- One review of each change. A difference of two or three is chance.
- A commit message says more than an owner would write in a comment.
- Bugs were often repaired within days of each other, so a lesson and a later bug can be alike.
- This says nothing about what lessons do for the coder.
