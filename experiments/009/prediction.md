# Experiment 9: what we expect

Written on 30 December 2026, before the first paid run, by Claude. The owner has not made one yet.

The prediction is written down: yes

| | Expected |
| --- | --- |
| Old changes where the reviewer finds at least one of the bugs found later | 5 of 13 |
| Old changes it rejects for any reason | 9 of 13 |
| Its other shown problems that are repaired today | half |
| Cost | $7 |

A bug counts as found when a blocking finding's test fails on the old change and right before the later repair, and passes right after
it. When the test does not settle it, Claude reads the finding and says so in the results. A mention in a note is counted apart.

The rules, set before the run:

1. At least 4 of 13: the README may say that the reviewer finds real bugs of this repository and not only planted ones, with the number,
   and we suggest to the owner a review of the latest unreleased changes from time to time.
2. Fewer: the README says that number just as plainly, next to the 10 of 10 planted ones, and we suggest no such review.
3. A problem that is still there today goes to the owner in private first when it could be a security one.
