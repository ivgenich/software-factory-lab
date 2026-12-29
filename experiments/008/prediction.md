# Experiment 8: what we expect

Written on 29 December 2026, before the first paid run, by Claude. The owner has not made one yet.

The prediction is written down: yes

| | Expected |
| --- | --- |
| Wrong changes rejected | 10 of 10, as in experiment 2 |
| of these, the planted mistake shown by a test the script ran | 8 |
| Right changes rejected | 4 or 5 of 10 |
| Wrong changes that are right after the repair | 7 of 10 |
| Right changes that the repair breaks | 0 |
| Cost of a review against experiment 2 | 20 % more |

The rules, set before the run:

1. The reviewer keeps its new task, a test for every blocking finding, only if it still rejects at least 9 of the 10 wrong changes for the
   planted mistake and the script can show at least 7 of them. Otherwise it goes back to the old one.
2. The repair round stays only if at least 6 of the 10 wrong changes are right after it and it breaks none of the right ones.
