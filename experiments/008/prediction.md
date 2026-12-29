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

## The missing repairs

Written on 29 December 2026, after the first round's results and before the repairs of the right changes, by Claude. The owner agreed to
about $3. The six rejected right changes go to the coder with the first round's reviews and tests; nothing is reviewed again.

| | Expected |
| --- | --- |
| Right changes that still pass the real fix's tests | 5 of 6 |
| The one that does not | case 1 |
| The reviewer's tests pass after the repair | all 8 |
| Cost | $2.60 |

In case 1 the issue wants `red_flag_note` first and one of the real fix's tests wants it second. A repair that follows the issue fails that
test. The table counts it as not right, but it does not count as broken for rule 2 when this is the only thing that fails. We say so
now because the wrong change of case 1 already ended that way. Any other failure of the real fix's tests counts as broken, and then the
repair round leaves the line, as rule 2 says.
