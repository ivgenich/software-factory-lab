# Experiment 12: does the reviewer find more real bugs when it thinks longer?

Status: planned, 31 December 2026. No review has run yet.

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
