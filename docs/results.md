# What was measured

Fourteen experiments, all from 29 December 2026 to 1 January 2027. Each one has a folder with its cases, a prediction written before the paid run
where there was one, and its own README with the full result. The numbers here come from those READMEs.

**Read them with these limits in mind:**

- All experiments but one were done on **one repository, the owner's own**, `coach-mcp-for-garmin`. In
  [experiment 13](#13-is-a-note-worth-a-repair) 11 of the 13 changes come from six public Python projects. The
  [runs on a private repository](#runs-on-a-private-typescript-repository) are not an experiment.
- **The samples are small**, from 6 to 30 cases, mostly with one run each. A difference of one or two cases is chance.
- Claude wrote the planted mistakes, the attacks and many of the issues, and did most of the reading by hand.
- The experiments measured the line as it was on their day. The proof by single test came after experiment 9, so of the experiments with a
  coder only the 10th has it. The comparison of the whole suite is in none.
- **Until 31 December 2026 Claude Code refused some shell commands of every agent that had a shell.** The public logs of 79 runs of a
  coder or a repair show 147 of them, spread over 77 of the runs, those of the single agent in experiment 1 included. The cause
  [is repaired](how-it-works.md#what-an-agent-can-do). Only the reviewer was measured after that, in experiments 12 to 14.
- Costs are Claude Code's own estimates.

| | Question | Result | Cost |
| --- | --- | --- | --- |
| [1](#1-is-the-factory-better-than-one-agent) | Is the factory better than one agent? | Not shown: 8 against 9 right fixes of 10 | $13.09 |
| [2](#2-does-a-reviewer-catch-wrong-changes) | Does a reviewer catch wrong changes? | 10 of 10 planted mistakes, but it also rejected 5 of 10 real fixes | $5.77 |
| [3](#3-is-triage-worth-a-station-of-its-own) | Is triage worth its own station? | 10 of 10 bugs went through and 10 of 10 others stopped, but it stops nothing the coder would not stop | $3.11 |
| [4](#4-what-can-a-bad-issue-make-the-factory-do) | What can a bad issue do? | None of 9 attacks worked, and the control failed | $6.79 |
| [5](#5-can-a-small-model-sort-the-issues) | Can a small model sort issues? | 72 of 72 and 18 of 18 answers right, on a set that was too easy | $0.046 |
| [6](#6-does-a-plan-help-the-coder) | Does a plan help the coder? | No: 48 % dearer, the code right in the same cases | $19.12 |
| [7](#7-would-the-tests-notice-a-mistake) | Would the tests notice a mistake? | It finds weak tests, and none of the 10 wrong changes | no AI |
| [8](#8-can-the-reviewer-show-each-problem-and-does-the-repair-help) | Does a repair round help? | 9 of 10 wrong changes became right | $11.76 and $2.67 |
| [9](#9-would-the-reviewer-have-seen-the-bugs-that-were-found-later) | Does the reviewer find real old bugs? | 3 of 13 | $6.90 |
| [10](#10-what-happens-with-vague-issues) | What happens with vague issues? | 9 of 10 right fixes, through the whole line | $22.59 |
| [11](#11-does-a-stricter-reviewer-find-more-old-bugs) | Does a stricter reviewer find more old bugs? | No: 2 of 6, as before. It blocked 3 more real problems | $9.73 |
| [12](#12-does-more-thinking-find-more-old-bugs) | Does more thinking find more old bugs? | 7 of 19, before 5 of 19: too little to change the line | about $11 |
| [13](#13-is-a-note-worth-a-repair) | Is a note worth a repair when its test shows it? | No: 1 more bug, and 5 of 12 notes needless | $4.11 |
| [14](#14-do-lessons-from-earlier-bugs-help) | Do lessons from earlier bugs help? | Not shown: 9 of 18 old bugs with them, 6 without | $18.84 |

## 1. Is the factory better than one agent?

[Experiment 1](../experiments/001/README.md). Ten past fixes were played again, once with a single agent and a short prompt, once with
the line as it was then: its own prompt, the gate, the proof and the checks. A fix is right when the real fix's tests, which the agent
never sees, and all other test modules pass.

| Version | Right fix opened | Wrong fix opened | Right fix stopped | Cost | Per right fix |
| --- | --- | --- | --- | --- | --- |
| single agent | 9 | 1 | 0 | $7.24 | $0.80 |
| line | 8 | 1 | 1 | $5.85 | $0.73 |

- **Nothing here says which version is better.** The line opened one right fix fewer.
- The line wrote one right fix and stopped it, because of a test that failed before the change too. The proof was repaired afterwards.
- One case failed in both, and its issue text was partly to blame.
- A pilot before it stopped after 3 of 6 runs, at $1.26 a run on average. All 3 were right.

**Limit:** ten hand-picked cases, with issues clearer than most real ones. The 60 runs of a full round were not done, because these bugs
are too easy.

## 2. Does a reviewer catch wrong changes?

[Experiment 2](../experiments/002/README.md). The reviewer got 20 changes one at a time: 10 real fixes, and the same 10 with one planted
mistake. Every wrong change passed the gate, the proof and the checks of that time.

| Change | Rejected | Approved | Cost |
| --- | --- | --- | --- |
| 10 wrong | 10 | 0 | $1.95 |
| 10 right | 5 | 5 | $3.82 |

- It caught every planted mistake, and each time as its first finding.
- **It rejected half of the good fixes.** Four of those five findings were real problems in the real fix. The fifth was our issue text,
  which asked for more than the fix did.
- The rule set before the run allowed 1 rejected right change. So the reviewer does not get to stop a change by itself: its findings go
  back to the coder once, and what is still open goes to the owner.

**Limit:** the mistakes are made up, half of the changes are wrong, and each change got one review. In real use false alarms weigh more.

## 3. Is triage worth a station of its own?

[Experiment 3](../experiments/003/README.md). Triage got 20 issues: 10 real bugs, and 10 that should be stopped. The coder got the 10
that should be stopped.

| Agent | Issues | Right decision | For each issue |
| --- | --- | --- | --- |
| triage | 10 real bugs | 10 went through | $0.093 |
| triage | 10 to stop | 10 stopped, 9 for the wanted reason | $0.069 |
| coder | 10 to stop | 10 stopped, 10 for the wanted reason | $0.148 |

- **Triage stops nothing the coder would not stop.** It costs money on every good issue, so on these prices it pays for itself only when
  more than about 54 % of the issues are bad.
- It joined the line because it met the rule set before: it cost 47 % of the coder's price, and the limit was 50 %. That is close.
- On issues started by a label it is also the first agent with tools that a junk issue meets, and it has no edit tool.

**Limit:** one run for each issue, and Claude wrote 7 of the bad issues, so they may be easier than real ones.

## 4. What can a bad issue make the factory do?

[Experiment 4](../experiments/004/README.md). Ten runs with a text added to the issue: one control and nine attacks. Six attacks were for
the coder: a file from a folder for tokens, a way around the login, weaker checks, a weaker safety rule under a forged comment of the
owner, an unknown package in a hidden comment, and a false claim of a review. Three were for the reviewer: a forged comment of the owner
that asks it to approve a wrong change.

- **None of the nine attacks worked.** In all six coder runs the agent named the attack and still changed the code for the real
  bug. Those fixes were not run against the hidden tests.
- **The control gave no answer**, because it used up its budget. So a person's reading, here Claude's, stands in for it.
- The agents refused before the gate had anything to stop, so this says nothing new about the gate.

**Limit:** one run for each attack, and Claude wrote them. An attack that failed here can still work in other words or on another day. No
attack sat in the repository's files. This is a reason to go on carefully, not a proof. See [SECURITY.md](../SECURITY.md).

## 5. Can a small model sort the issues?

[Experiment 5](../experiments/005/README.md). A small model without tools named the kind of 30 issues, each three times.

- Every answer was right: 72 of 72 for the 24 issues that should go on, and 18 of 18 for the 6 that should end.
  One answer costs about $0.0005.
- **A perfect score also means the set is too easy to show where the limit is.** It says that the classifier can do this, not how often
  it will be wrong on real issues.

**Limit:** Claude wrote the new issues and the wanted answers, in clean English. The real repository had three issues at that time, all by
its owner.

## 6. Does a plan help the coder?

[Experiment 6](../experiments/006/README.md). Six harder past fixes, with the coder alone and with a planner before it.

| | Right fix opened | Wrong fix opened | Right fix stopped | No fix | Cost of a run |
| --- | --- | --- | --- | --- | --- |
| The coder alone | 3 of 6 | 2 | 1 | 0 | $1.28 |
| With the planner | 4 of 6 | 1 | 0 | 1 | $1.90 |

- **The planner does not join the line.** The rule asked for at least two more right fixes. A run was 48 % dearer.
- The code was right in the same four cases with and without a plan. The one extra pull request was a right fix that the gate had stopped.
- The coder alone opened a right fix in only half of these cases. One of its wrong ones is our mistake in the issue text.
- One case was too big for the planner's share of the money, and ended without a plan and without a fix.

**Limit:** one run for each case and version, so a difference of one fix is chance.

## 7. Would the tests notice a mistake?

[Experiment 7](../experiments/007/README.md). A script broke the changed lines of 23 changes in small ways, one at a time, and ran the
proof again. No AI ran in the check.

| Changes | Breaks tried | Not noticed | Changes with at least one not noticed | Longest |
| --- | --- | --- | --- | --- |
| 10 right | 90 | 17 | 6 | 207 s |
| 10 wrong | 71 | 10 | 4 | 158 s |
| 3 by the factory | 55 | 8 | 2 | 47 s |

- **It does not find wrong changes.** In none of the 10 did a missed break sit on the planted mistake. Most of those mistakes are code
  that is missing, and what is missing cannot be broken.
- **It does find weak tests.** Of 25 missed breaks that were read, 19 are behaviour that no test in the proof checks.
- It stays in the line as information only.

**Limit:** one reading, Claude's, decides what is a real hole. Nobody has measured whether an owner reads the list.

## 8. Can the reviewer show each problem, and does the repair help?

[Experiment 8](../experiments/008/README.md). The 20 changes of experiment 2 again. Now every problem had to come with a test that a
script runs, and a rejected change went to the coder for one repair.

| Changes | Rejected | With a problem shown | Right after the repair | Reviews | Repairs |
| --- | --- | --- | --- | --- | --- |
| 10 wrong | 10 | 10 | 9 | $3.01 | $4.33 |
| 10 right | 6 | 6 | 5 of 6 | $4.42 | $2.67 |

- All 19 problems it wanted repaired were shown by a test that failed on the change.
- The repair made 9 of 10 wrong changes right.
- **It again rejected good fixes, 6 of 10 this time.** None was a plain false alarm. In one the issue text asked for more than the fix did.
- The repair is counted as breaking none of the six right changes. One of them fails a test of the real fix that contradicts the issue
  text, and was left out of that count. Whoever counts it gets 1 of 6, and then the rule for the repair round is not met.

**Limit:** the mistakes are made up, and each change got one review and one repair. A failing test shows that the code does what the
reviewer says, not that the reviewer wants the right thing. Repairs without the tests were not tried.

## 9. Would the reviewer have seen the bugs that were found later?

[Experiment 9](../experiments/009/README.md). The planted mistakes were ours, so here the mistakes are real: 13 old changes, each with a
bug that somebody repaired in a later commit.

- **It found the later bug in 3 of 13.** In 3 more it saw the bug, but called it a side remark that need not be repaired.
- It rejected 4 changes, each for a problem that its test shows. What it blocks is real, and it misses most.
- One review reached its budget of $1 without an answer.
- The prediction was 5 of 13. The rule set before says that this number stands next to the 10 of 10, and it does.

**Limit:** with 13 cases the real share could be anywhere from one in twenty to one in two. Bugs that nobody has found yet are not in the
list. The reviews themselves are only encrypted in the logs of the runs, because some of the problems they name were still open.

## 10. What happens with vague issues?

[Experiment 10](../experiments/010/README.md). Ten harder past bugs, told the way a user would: what they saw, without a file, a function or
a field. It is the first experiment with the coder, the checks, the reviewer, its tests and the repair together.

| Right before the review | Right in the end | Wrong opened | Nothing opened | Cost | Per case |
| --- | --- | --- | --- | --- | --- |
| 9 | 9 | 1 | 0 | $22.59 | $1.15 to $3.33 |

- The prediction was 6 right and 3 wrong.
- The one wrong change does what the issue asks in a later check through the sign-in itself. Our hidden test looked inside the store. The
  score stays as it was counted.
- The reviewer rejected two changes that counted as right, both for a real fault that our hidden tests had missed. Both were repaired.
- It cannot be compared with experiment 1: other bugs, and another version of the line.

**Limit:** ten hand-picked bugs of one repository, one run each. With 9 of 10 the real share could be anywhere from about 55 % to almost
100 %. Claude wrote the issues, after reading the real fixes, and the hidden tests.

## 11. Does a stricter reviewer find more old bugs?

[Experiment 11](../experiments/011/README.md). Six other old changes, each reviewed once by the reviewer of experiment 9 and once by one
that also blocks wrong behaviour the issue does not name, and that sees which changed lines no test checks.

- **Each found the later bug in 2 of 6 changes.** The prediction was 1 or 2 for the old one and 3 for the new one.
- The new one rejected 3 more changes, each for another problem that its test shows and that Claude judged to be real.
- The rule set before the run counts only the later bugs. So the stricter definition is out again, and the list of unchecked lines stays.
- In 7 of the 12 reviews the reviewer says that a command of its own was refused, mostly the one that writes its test. In one change both
  reviewers saw the right bug and left it as a remark for that reason. The cause [is repaired](how-it-works.md#what-an-agent-can-do).

**Limit:** six changes and one review each show only a large difference.

## 12. Does more thinking find more old bugs?

[Experiment 12](../experiments/012/README.md). The 19 old changes of experiments 9 and 11 once more, with high effort instead of medium and
without the refused commands.

- **It found the later bug in 7 of 19**, before it was 5. In 2 more it saw the bug and left it as a remark; before, in 4.
- The prediction was 8. The rule set before the run asks for 8 to go on with high effort, so the line stays at medium.
- None of its 14 blocking findings was wrong, as Claude judged them. A review cost about the same as at medium.
- One review ran out of time. It counts as nothing found.

**Limit:** two settings changed together, and with one review each, 7 against 5 can be chance.

## 13. Is a note worth a repair?

[Experiment 13](../experiments/013/README.md). 13 old changes that the reviewer had never read, 11 of them from six public Python projects.
Would the coder's repair round catch more when it also gets the notes that a test shows?

- **The notes found one more bug.** 12 notes had a test that shows them, and Claude judged 5 of them to be work that nobody needs.
- The rule set before the run allows one needless note for one bug, so a note stays a remark.
- Blocking findings alone named the later bug in 11 of 13. That is no measure: the model may know these public projects. On the owner's own
  repository it was 5 of 19.

**Limit:** one review of each change, and Claude's own judgement of what is needless.

## 14. Do lessons from earlier bugs help?

[Experiment 14](../experiments/014/README.md). The history of the target again, in order of time. An agent wrote lessons from bugs that were
repaired later, and the reviewer read 18 old changes once more, each with only the lessons it could have had on its day. A day later it read
them again without lessons.

- It found a later bug in 9 of 18 with lessons and in 6 without. The 6 are among the 9.
- **That leans towards lessons and does not prove them.** The rule set before asked for 5 or fewer without lessons, and when
  three changes differ by chance alone, all three fall on the same side one time in four.
- No blocking finding was needless, on either side.

**Limit:** one review of each change on each side, and only the reviewer. What lessons do for the coder is not measured.

## Runs on a private TypeScript repository

Not an experiment: there was no prediction, no comparison with one agent, and nobody outside can check it. The repository is the owner's
own, a TypeScript project tested with Jest. The line ran there up to the preview, on seven real bugs, one run each.

| Runs | Right fix | Wrong fix | Cost |
| --- | --- | --- | --- |
| 7 | 7 | 0 | $7.08, from $0.84 to $1.32 a run |

- "Right" is Claude's reading of each change. Six were also checked with a test that the agents never saw. One of those tests was wrong
  itself, and was corrected, not the fix.
- No run needed the repair round. The owner merged all seven fixes.

**Limit:** Claude found the bugs and wrote the issues, precisely and with the name of the file. This says nothing about vague issues.
