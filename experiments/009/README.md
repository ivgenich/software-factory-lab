# Experiment 9: would the reviewer have seen the bugs that were found later?

Status: done, 30 December 2026.

In experiments [2](../002/README.md) and [8](../008/README.md) the reviewer caught 10 of 10 mistakes, but we had put them there. Here the
mistakes are real. It got 13 old changes of the target as they were on their day, with the commit message as the issue. Each of them
has a bug that somebody repaired in a later commit. That repair is the answer key, and the reviewer never saw it.

**It found the later bug in 3 of 13.** In 3 more it saw the bug, but called it a side remark that need not be repaired.

## Which changes

We took the target's small repairs that change code and a test, and asked git who last wrote the repaired lines. That gave 68 pairs of an old
change and a later repair. For each, we ran the repair's own test on the old change. Claude then read them and kept a pair only when

- the test fails on the old change because of the problem, not because it calls something that did not exist yet,
- the repair corrects behaviour, not a text or a new wish, and
- the old change has at most 600 changed lines and 12 files.

One more was left out because experiment 2 had already used it. No AI review was run before this list was final.

## Results

[Run 52685042272](https://github.com/ivgenich/software-factory-lab/actions/runs/52685042272) and, for cases 1 and 2,
[run 52685388651](https://github.com/ivgenich/software-factory-lab/actions/runs/52685388651): their first jobs stopped before the review, because their
packages need Python 3.14. Together $6.90, $0.53 a review.

| Case | Verdict | The bug that was found later | Did the reviewer find it? |
| --- | --- | --- | --- |
| 1 | approve | a `Basic` header written as bytes is not hidden | seen, only a remark |
| 2 | approve | training notation such as `<Tempo:20min>` is removed from free text | seen, only a remark |
| 3 | approve | a multisport file's list of sessions is not bounded | no |
| 4 | approve | a nested autolink is left; cleaning a text twice changes it | both seen, only remarks |
| 5 | approve | a huge whole number still ends in an `OverflowError` | no |
| 6 | approve | a small file with many laps keeps the server busy for a minute | no |
| 7 | reject | nothing is re-derived when no account is recorded, the normal case without a worker | **yes**, its test passes after the repair |
| 8 | reject | closing an open quote makes a log line one character too long | no, it rejected for something else |
| 9 | reject | long and mixed-quote values stay in the log | **yes**, by reading, not by its test |
| 10 | approve | reference-style images and autolinks stay in the text | no |
| 11 | reject | the new text for a too long course reaches the user as an internal error | **yes**, its test passes after the repair |
| 12 | none | a session already done today is swapped | no, it reached its budget of $1 without an answer |
| 13 | approve | the owner's reconnecting client is evicted before new ones of strangers | no |

It rejected 4 changes, and every rejection was for a problem that its test shows. So on real changes it is careful: what it blocks is
real, and it misses most.

Some problems that it named are still in the target today. The owner got them in private. For the same reason the reviews are only
encrypted in the logs of the runs.

## Against the prediction

| | Predicted | Result |
| --- | --- | --- |
| Changes where it finds a later bug | 5 of 13 | 3 of 13 |
| Changes it rejects | 9 of 13 | 4 of 13 |
| Its other shown problems that are repaired today | half | told to the owner only |
| Cost | $7 | $6.90 |

## What we do with it

Rule 2 of `prediction.md` applies, because 3 is fewer than 4: the README says this number next to the 10 of 10, and we do not suggest
a regular review of old changes. Nothing in the line changes. The reviewer stays, as one more pair of eyes and not as a proof that a
change is right.

What we learned for a next version: in cases 1, 2 and 4 the reviewer had the right input in its hands and judged it as outside the issue or
as harmless. The line repairs only what blocks, so these would have gone to the owner as remarks.

## Limits

- 13 changes of one repository, one review each. With so few, the real share could be anywhere from one in twenty to one in two.
- The target's own reviews by Claude had found many of the later bugs, so the list leans towards what a model can find. Bugs that nobody
  has found yet are not in it.
- Claude chose the pairs, wrote the words in the table and decided case 9 and the remarks by reading.
- A commit message is written after the work, and says more than most issues.
