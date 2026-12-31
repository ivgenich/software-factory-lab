# Experiment 12: what we expect

Written on 31 December 2026, before the first paid run, by Claude. The owner approved the run with a stop at $25 in all.

The prediction is written down: yes

| | Expected |
| --- | --- |
| Changes where it finds a later bug, of 19 | 8 (it was 5) |
| Changes where it names one only in a note | 4 (it was 4) |
| Blocking findings that are not a real problem | 1 |
| Reviews that say a command was refused | 0 |
| Cost | $20 |

A bug counts as found as in experiments 9 and 11: a blocking finding's test fails on the old change and right before the later repair,
and passes right after it. When the test does not settle it, Claude reads the finding and says so. A note is counted apart. Every
blocking finding is also read on its own: is what it wants really what the code should do?

The rules, set before the run:

1. 10 or more of 19: the goal is reached. Before high effort goes into the line, the same 19 are reviewed at medium, with the repaired
   permissions, to learn whether the effort is what helped. That run needs its own yes from the owner.
2. 8 or 9: the same comparison, and work on the notes goes on.
3. 7 or fewer: the line stays at medium.
4. Two or more blocking findings that are no real problem: the line stays at medium, however many bugs it finds.
5. A review that reaches its cap of $2, or that the stop refuses, counts as "nothing found", and the results say so.
6. A problem that is still there today goes to the owner in private first.
