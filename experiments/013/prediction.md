# Experiment 13: what we expect

Written on 31 December 2026 by Claude, before any review of these cases. A paid run needs the owner's yes first.

The prediction is written down: yes

| | Expected |
| --- | --- |
| Changes where a blocking finding is the later bug, of 13 | 4 |
| Changes where only a note with a test is the later bug | 1 |
| Notes that go to the repair because their test shows them | 5 |
| Of these, notes whose repair nobody needs | 2 |
| Cost | $8 |

A bug counts as found as in experiments 9, 11 and 12: the finding's test fails on the old change and right before the later repair, and
passes right after it. When the test does not settle it, Claude reads the finding and says so. "Nobody needs" means that the behaviour the
note wants is not better for a user than what the change does. Claude judges that by reading, before looking at which later bug it is.

The rules, set before the run:

1. Two or more changes where only a shown note is the later bug, and no more needless notes than that number: the notes stay in the repair.
2. One such change: the notes stay when at most one of them is needless.
3. No such change, or more needless notes than rules 1 and 2 allow: notes are remarks again, and the change of 31 December comes out.
4. A review that reaches its cap of $1.50 or its time, or that the stop refuses, counts as "nothing found", and the results say so.
5. A problem that is still there today in the owner's own repository goes to the owner in private first. One in a public project is not
   published here before somebody checked whether it is known there.
