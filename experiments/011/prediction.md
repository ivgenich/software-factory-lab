# Experiment 11: what we expect

Written on 30 December 2026, before the first paid run, by Claude. The owner has not made one yet.

The prediction is written down: yes

| | Old reviewer | New reviewer |
| --- | --- | --- |
| Changes where it finds a bug that was repaired later | 1 or 2 of 6 | 3 of 6 |
| Changes where it names one only in a note | 1 | 0 |
| Blocking findings that are not a real problem | 0 | 1 |
| Cost | $3.20 | $3.80 |

A bug counts as found when a blocking finding's test fails on the old change and right before the later repair, and passes right after
it. When the test does not settle it, Claude reads the finding without knowing which reviewer wrote it, and says so in the results. A
note is counted apart. Every blocking finding is also read on its own: is what it wants really what the code should do?

The rules, set before the run:

1. The new reviewer finds a later bug in more changes than the old one, and at most one of its blocking findings is no real problem: it
   stays, and the README gets both numbers.
2. It finds no more: the new definition of `blocking` goes out again. The list of breaks stays only if it led to a finding.
3. Two or more of its blocking findings are no real problem: the definition goes out again, however many bugs it finds, because a right
   change that is blocked costs the owner a review and a repair.
4. A problem that is still there today goes to the owner in private first.

## Added after cases 1 to 5, before case 6

The first round cost $8.41 for ten reviews, and its stop then refused both reviews of case 6, which has not been reviewed by anyone. The
two run in a round of their own ("rest") with $1.20 each instead of $1.50, so the total stays under the $11 that the owner approved. If
the cap cuts a review off, it counts as "nothing found", and the results say so. The rules above do not change. So far each reviewer has
found a later bug in two of the five changes.
