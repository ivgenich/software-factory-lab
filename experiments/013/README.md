# Experiment 13: is a note worth a repair when its test shows it?

Status: planned, 31 December 2026. No review has run yet.

In experiment [12](../012/README.md) the reviewer saw 9 of 19 later bugs, but left 2 of them as a note. Since then a note whose test fails on
the change goes to the coder too, for the one repair round. Does that catch more real bugs, or does it only make work?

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
