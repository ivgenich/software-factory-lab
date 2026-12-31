# Experiment 12: does the reviewer find more real bugs when it thinks longer?

Status: done, 31 December 2026. It found 7 of 19, so by the rule set before, the line stays at medium.

In experiments [9](../009/README.md) and [11](../011/README.md) the reviewer found 5 of 19 bugs that were repaired later. It ran at
medium effort each time, as in the line, and Claude Code refused some of its commands. Here the same 19 changes are reviewed once more,
with two settings changed and no word of its task written for these cases:

- **Effort** is `high`.
- **Permissions** are the repaired ones. The run starts only after that repair is on `main`.

The words of its task are those of the line on that day. It gets no list of untested breaks, as in the 19 reviews it is compared with.
Each review may cost $2. Cases 1, 10 and 19 come first and show the price; the other 16 follow.

`cases.json` says where each case comes from: `009-7` is case 7 of experiment 9.

## Limits, known before the run

- Both settings change together, so a gain does not say which one did it. That needs a second run at medium.
- One review of each change, then and now. A second review can go the other way, so a difference of two or three is chance.
- The 19 changes come from one repository, and most later repairs come from reviews by Claude.
- In about half of the 19, the bug was there before the change. Approving such a change is no plain mistake, so 19 is not the goal.

## Results

[Run 52961910838](https://github.com/ivgenich/software-factory-lab/actions/runs/52961910838) for the first 3 cases and
[run 52962382406](https://github.com/ivgenich/software-factory-lab/actions/runs/52962382406) for the other 16.

| | Before, medium | Predicted | Result |
| --- | --- | --- | --- |
| Changes where it finds a later bug, of 19 | 5 | 8 | **7** |
| Changes where it names one only in a note | 4 | 4 | 2 |
| Blocking findings that are not a real problem | 0 | 1 | 0 |
| Refused commands | not counted | 0 | 2, in 2 reviews |
| Reviews without an answer | 1 | | 1 |
| Cost | $11.56 | $20 | $10.64, and one review whose cost is unknown |

- **In all 7 the finding's own test settles it**: it fails on the old change and right before the later repair, and passes after it.
- **One review ran out of its 25 minutes** and gave no answer. By rule 5 it counts as nothing found, and it was not run again. Before, the
  reviewer had found that bug. Its cost is not in the log; it could be $2 at most.
- It rejected 9 changes. In the 2 without the later bug, the tests of its findings show other problems.
- Claude read all 14 blocking findings and judged each to be real. Thirteen are shown by their test in Claude's own run of it. The other one
  needs a machine without one of the packages, and rests on what the reviewer ran.
- High effort cost no more: $0.59 a review, against $0.61 before. The longest one that finished took 15 minutes.

Which case went which way will follow here. The owner is about to judge some of these changes without knowing the answer.

## What we do with it

Rule 3 of [prediction.md](prediction.md) applies: 7 or fewer, so the line stays at medium. 7 against 5 can be chance.

Two more bugs were seen and left as a note. What to do with such notes is the next step, on changes that no reviewer has read yet.
