# Experiment 7: what we expect

Written on 29 December 2026, before the first run on these changes, by Claude. The owner has not made one yet.

The prediction is written down: yes

- Wrong changes: in 3 of the 10 a break nobody noticed sits on the same line as the planted mistake. The other mistakes are code
  that is missing, and this check cannot see what is not there.
- Right changes: 7 of the 10 have at least one unnoticed break, 2 or 3 in the middle case.
- The three changes the factory itself made: at least one has an unnoticed break that is a real hole in its test.

The check stays in the line, as information only, when

1. the middle right change has at most 5 unnoticed breaks, so that a person can read them,
2. no change needs more than 10 minutes, and
3. at least half of the unnoticed breaks we read by hand are real holes, not breaks that change nothing.

Otherwise it goes out again. It never stops a change, whatever comes out.
