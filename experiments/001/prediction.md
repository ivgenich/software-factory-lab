# Experiment 1: what we expect

Written on 29 December 2026, before the first paid run. A round does not start without the next line.

The owner's prediction is written down: yes

Right fixes opened as a pull request:

| Whose prediction | Single agent | The factory's line |
| --- | --- | --- |
| Ivgeni | at least 9 of 10 bugs | the same |
| Claude | 22 of 30 runs | 24 of 30 runs |

Claude also expects 8 wrong fixes opened by the single agent and 4 by the line: most of the value comes from the gate that
stops a wrong change, not from better fixes.

If Ivgeni is right, both versions are near the top and ten cases like these cannot show which one is better.

The pilot (3 cases, one run each) tests the machinery, not these predictions. If the single agent solves all three, harder
cases are considered before the full round.

A station stays in the line when, out of 30 runs, it adds at least 3 right fixes or removes at least 3 wrong ones.
