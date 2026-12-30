# Experiment 10: what we expect

Written on 30 December 2026, before the first paid run, by Claude. The owner has not made one yet.

The prediction is written down: yes

| Of 10 cases | Expected |
| --- | --- |
| The coder's change is right before the review | 5 |
| A right change is opened in the end | 6 |
| A wrong change is opened | 3 |
| Nothing is opened: a question, a stop, or no money left | 1 |
| Cost | $23 |

The rules, set before the run:

1. The share of right changes goes into the results as it is, next to the 8 of 10 and 3 of 6 with precise issues. The three rounds used other
   cases and other versions of the line, so the difference says nothing about the improvements of pull request 43.
2. Every case that is not right is read by hand and gets one cause: the coder missed a part, the issue leaves it open, our hidden test
   wants too much, or the line stopped a right change. The score stays as the scripts counted it, also when the cause is ours.
3. A change to the line follows only from a cause that shows in at least two cases, or from a stop of a right change.
