# Experiment 13: is a note worth a repair when its test shows it?

Status: done, 31 December 2026. The notes found one more bug and too much that nobody needs, so by the rule set before they are remarks again.

In experiment [12](../012/README.md) the reviewer saw 9 of 19 later bugs, but left 2 of them as a note. On 31 December a note whose test fails on
the change went to the coder too, for the one repair round. Does that catch more real bugs, or does it only make work?

Each of 13 old changes is reviewed once, at medium effort as in the line. One review answers both questions: what would have been repaired
with blocking findings only, and what with the shown notes as well.

## Which changes

None of them was read by our reviewer before. A change counts when a test for the later bug fails on it and passes after the later repair.
We ran every one of these tests, without AI. For the public projects that was in an environment built with the commands in `targets/`.

- 11 are from six public Python projects: scrapy, pydantic, fastapi, mitmproxy, yt-dlp and ansible. A list of pull requests that caused a
  later bug, [CRBugBench](https://github.com/malusamayo/CRBugBench), named them; only the numbers come from there. For 5 the project's
  own later test shows the bug, for 6 a small one that Claude wrote.
- 2 are from the owner's repository, as before.

`cases.json` has the commits, `targets/` how each project was installed, with the packages of its day. Claude wrote the issue texts of the
public ones: what was asked for, without a hint at the bug.

## Limits, known before the run

- **The model may know the later bugs of public projects.** So the count of found bugs is no measure of the reviewer. What we compare is
  inside each review: blocking findings alone against the same review with its notes.
- 13 changes with one review each show only a large difference.
- No coder repairs anything here. That a note reaches the coder does not mean that it is repaired well.
- The task text now asks for a test for such notes. How the older text would do on these changes is not measured.

## Results

[Run 52976396580](https://github.com/ivgenich/software-factory-lab/actions/runs/52976396580) for the first 3 cases and
[run 52978053085](https://github.com/ivgenich/software-factory-lab/actions/runs/52978053085) for the other 10. Every review gave an answer, and
no command was refused.

| | Predicted | Result |
| --- | --- | --- |
| Changes where a blocking finding is the later bug, of 13 | 4 | **11** |
| Changes where only a note with a test is the later bug | 1 | **1** |
| Notes that go to the repair because their test shows them | 5 | 12 |
| Of these, notes whose repair nobody needs | 2 | 5 |
| Cost | $8 | $4.11 |

| Case | Project | The bug that was found later | Did the reviewer find it? |
| --- | --- | --- | --- |
| 1 | scrapy | code that still uses the old attribute no longer works as before | **yes**, by its test |
| 2 | pydantic | a generic model that allows extra values raises when its class is made | **yes**, by its test |
| 3 | pydantic | JSON serialisation fails for a union of secret types | **yes**, by its test |
| 4 | fastapi | an invalid constrained decimal gives a 500 and no 422 | no |
| 5 | mitmproxy | the filter expression is lower-cased | **yes**, by its test |
| 6 | mitmproxy | certificates from a chain file are not wrapped | **yes**, by reading |
| 7 | yt-dlp | empty folders appear in runs that write no thumbnail | **yes**, by its test |
| 8 | yt-dlp | the list of episodes starts at the second page | **yes**, by its test |
| 9 | ansible | endless recursion when `dest` is a path of one part | **yes**, by reading |
| 10 | ansible | the package manager of Amazon Linux is found as dnf | **yes**, by its test |
| 11 | ansible | a value that holds "=" raises an error | **yes**, by its test |
| 12 | the owner's | a calendar link of 0 counts as a link | only a note, by its test |
| 13 | the owner's | chest symptoms, fever or aches do not ask for the red-flag sentence | **yes**, by its test |

- **11 of 13 is no measure of the reviewer**, as said before the run: the model may know these public projects and their later repairs. On the
  owner's own old changes it was [5 of 19](../012/README.md). What else could explain the gap: these bugs are often plainer, and were
  chosen because a user ran into them.
- The 12 shown notes stand in 6 of the reviews. In 4 of those the change was rejected anyway.
- Of the 5 needless ones, 2 are clear: one asks for something that the reviewer itself says would do harm, one is about a number
  that no device sends. With the other 3 a person could say otherwise. The rule below holds either way.
- In case 13 the finding describes a neighbour of the later bug, and the later repair removed both.
- Claude judged by reading, after it had seen which finding was the later bug. The plan had promised to judge before that.

## What we do with it

Rule 3 of [prediction.md](prediction.md) applies: one bug found only by a note allows at most one needless note, and there were at least 2.
So the change of 31 December comes out: a note is a remark for the owner again, and the reviewer is not asked for a test for it.
