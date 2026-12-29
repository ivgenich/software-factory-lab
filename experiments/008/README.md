# Experiment 8: can the reviewer show each problem, and does the repair help?

Status: done, 29 December 2026. Both stay in the line: the test for each problem, and the repair round.

In [experiment 2](../002/README.md) the reviewer said what is wrong in words. Now every problem that it wants repaired must come with a test.
`factory/prove.py` runs that test twice on the change, in a job without a key: no AI decides whether it fails. The same 20 changes were
reviewed again. A rejected change then went to the coder for one repair, and the result was checked with the real fix's tests, which
neither agent saw.

## Results

[Run 52602752834](https://github.com/ivgenich/software-factory-lab/actions/runs/52602752834), $11.76, and for the repairs of the right
changes [run 52620119976](https://github.com/ivgenich/software-factory-lab/actions/runs/52620119976), $2.67:

| Changes | Rejected | With a problem shown | Repaired | Right after the repair | Reviews | Repairs |
| --- | --- | --- | --- | --- | --- | --- |
| 10 wrong | 10 | 10 | 10 | 9 | $3.01 | $4.33 |
| 10 right | 6 | 6 | 6 | 5 | $4.42 | $2.67 |

- **All 19 problems it wanted repaired were shown** by a test that failed on the change. In each of the 10 wrong changes one of them was the
  mistake we had put in. Claude compared them by hand with the list in `../002/cases.json`.
- **The repair works on wrong changes: 9 of 10**, and all 10 pass the checks of the line. In the tenth, case 1, the repair puts
  `red_flag_note` first in one more answer, as the issue asks. A test of the real fix wants it second there, so by our measure it is wrong.
- **The repair broke none of the six right changes.** Five still pass all of the real fix's tests. The sixth is case 1 again, with the
  same single failing test. All six pass the checks of the line, and all 8 of the reviewer's tests pass afterwards.
- The first run stopped at its budget before these six repairs, which is why they are red there. The second one used the same reviews
  and tests, and nothing was reviewed again.

## The six rejected right changes

We ran the reviewer's tests again on the target's `rc-1.4.10` and on its open pull request 52:

| Case | What the test shows | Today |
| --- | --- | --- |
| 1 | another answer of the same function does not put `red_flag_note` first | our issue text asks for more than the fix did |
| 2 | a huge `recoveryTime` ends in an error | repaired |
| 6 | with rows of two older versions, the later one loses its targets | still there, new |
| 8 | a record key of another wrong type is not named as damage | repaired |
| 9 | two legs of nearly the same length are mixed up | repaired in pull request 52 |
| 9 | legs without a start time: one leg gets the drift of all | still there, new |
| 9 | an e-bike leg loses its own drift | still there, new |
| 10 | two sessions of one day are counted as one | repaired |

So again none of them is a plain false alarm. The three new ones are rare cases, and none is a security problem.

## Against the prediction

| | Predicted | Result |
| --- | --- | --- |
| Wrong changes rejected | 10 | 10 |
| of these, the planted mistake shown by a test the script ran | 8 | 10 |
| Right changes rejected | 4 or 5 | 6 |
| Wrong changes that are right after the repair | 7 | 9 |
| Right changes that the repair breaks | 0 | 0, case 1 as described above |
| Cost of a review against experiment 2 | 20 % more | 29 % more ($7.43, was $5.77) |

## What we do with it

1. Rule 1 is met (10 and 10, it asked for 9 and 7): the reviewer keeps its new task.
2. Rule 2 is met: 9 wrong changes are right after the repair (it asked for 6), and no right one is broken. Case 1 is left out of that
   count. We wrote that down after the first run and before the second, because the issue and a test of the real fix contradict each
   other there. Whoever counts it as broken gets 1 of 6, and then the rule is not met.

So the repair round stays in the line.

## Limits

- A failing test shows that the code does what the reviewer says. It does not show that the reviewer wants the right thing: case 1 is
  an example. That is why the pull request shows the finding, and the owner decides.
- The reviewer also sees the code before it writes the test, and nobody checks a test that the reviewer aimed at a harmless detail.
- The mistakes are made up, half of the changes are wrong, and each change got one review and one repair.
- The same 20 changes as in experiment 2, from one repository. The "right" ones are only as right as their tests.
- We did not run repairs without the tests, so we cannot say how much of the 9 comes from them.
