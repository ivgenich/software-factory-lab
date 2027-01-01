# Experiment 14: what we expect

Written on 31 December 2026, before the first paid run, by Claude. The owner approved up to $15 for everything together.

The prediction is written down: yes

| | Expected |
| --- | --- |
| Changes where it finds a later bug, of 18 | 7 (5 at medium effort, 7 at high effort, both without lessons) |
| Blocking findings that are not a real problem | 1 |
| Cost of a review | $0.60 (it was $0.61) |
| Cost in all | $13 |

A bug counts as found as in experiments 9, 11 and 12: a blocking finding's test fails on the old change and right before the later repair,
and passes right after it. When the test does not settle it, Claude reads the finding and says so.

The rules, set before the run:

1. 10 or more of 18: lessons probably help. That is a reason for a direct comparison, not yet a proof.
2. From 3 to 9: no gain shown. Lessons stay as they are, and the README says so.
3. 2 or fewer, or two or more blocking findings that are no real problem: lessons may hurt the reviewer, and the owner is asked whether it
   should stop getting them.
4. A review that reaches its cap, or that the stop refuses, counts as "nothing found", and the results say so.
5. A problem that is still there today goes to the owner in private first.

## The same reviews without lessons

Written on 1 January 2027, before this round, by Claude. The result with lessons was known: 9 of 18. The owner approved up to $12 for it.
The same 18 changes, settings, reviewer and version of Claude Code, one day later. Only the lessons are missing.

| | Expected |
| --- | --- |
| Changes where it finds a later bug, of 18 | 7 |
| Blocking findings that are not a real problem | 0 |
| Cost in all | $9 |

The rules, set before the run. A bug counts as found as above, and the count by tests alone is given too (with lessons it was 7).

1. 5 or fewer: lessons probably help the reviewer. With 18 changes read once, that is a sign and not a proof.
2. From 6 to 12: no difference shown. What rose since the first reviews is then not to be put down to lessons.
3. 13 or more: lessons may hurt, and the owner is asked whether the reviewer should stop getting them.
4. A review without an answer counts as "nothing found", and the results say so.
5. No third round follows from this to get a clearer number.
