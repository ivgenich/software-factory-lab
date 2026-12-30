# Experiment 10: what happens with vague issues?

Status: done, 30 December 2026. **9 of 10 right**, one wrong change opened, $22.59. By the rules set before the run, no
prompt or check in the line changes. Only the shares of the budget did, see below.

In all earlier experiments the issue was precise: it named the tool, the field and the wanted result, and Claude had written it from the
real fix. People do not write like that. Here ten past bugs of `coach-mcp-for-garmin` come back as a user would tell them: what they saw, in
their own words, without a file, a function or a field.

It is also the first experiment with the whole way of a change: the coder, the gate and the checks, the reviewer, its tests, and the
repair. Classifier, triage, release note and lessons are left out: they do not change the code.

## Results

[Run 52744672683](https://github.com/ivgenich/software-factory-lab/actions/runs/52744672683), on commit `6f05028e`. Its title says "only
the free check", which was a mistake in the title.

| Of 10 cases | Expected | Measured |
| --- | --- | --- |
| The coder's change is right before the review | 5 | 9 |
| A right change is opened in the end | 6 | 9 |
| A wrong change is opened | 3 | 1 |
| Nothing is opened | 1 | 0 |
| Cost | $23 | $22.59 |

| Case | Coder | Reviewer | Repair | In the end | Coder's cost | Whole cost |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | right | approve | | right | $0.91 | $1.18 |
| 2 | right | reject | right | right | $1.78 | $3.33 |
| 3 | right | approve | | right | $1.92 | $2.44 |
| 4 | right | approve | | right | $1.90 | $2.60 |
| 5 | right | approve | | right | $0.68 | $1.23 |
| 6 | right | approve | | right | $2.17 | $2.78 |
| 7 | right | approve | | right | $0.73 | $1.15 |
| 8 | right | approve | | right | $1.77 | $2.50 |
| 9 | right | reject | right | right | $1.54 | $3.16 |
| 10 | wrong | approve | | wrong | $1.65 | $2.21 |

**The one wrong change was most likely judged wrongly by us.** In case 10, strangers push the owner's new client out of a full list during
its sign-in. The real fix never pushes such a client out. The coder's change lets it go, keeps it aside, and brings it back on approval.
Our hidden test asks the store whether the client is still in the list, which the person who wrote the issue cannot see.
[A check through the sign-in itself](checks/10_sign_in.py), written afterwards, gives:

| | Before | Real fix | Coder's change |
| --- | --- | --- | --- |
| The list fills up during the sign-in | fails | passes | passes |
| The list is full before the sign-in | fails | fails: the new client is refused | passes |

The cause by our rules is "our hidden test wants too much". The score stays 9 of 10, as the scripts counted it.

**The reviewer found two real faults that our hidden tests missed**, in cases 2 and 9, each shown by a test that failed. Both changes counted
as right already, and both were still right after the repair. So "right before the review" is kinder than it sounds. The real fixes do not
have these two faults.

**The money.** Five of ten coders spent more than $1.75, which was the coder's own share of the usual $5. Without the unspent money of the
agents before it, which pull request 43 added, they would have reached their limit. This is worked out from the costs, not measured. The
dearest coder, $2.17, came close to its limit of $2.20 here. No reviewer spent more than $0.73 of its $1.50.
So the shares were changed afterwards. That follows from the costs, not from the rules: 45 % for the coder and 20 % for the reviewer, who now
also gets what the agents before it left.

No change was stopped by the gate, and none had more than 8 files.

## What counts as right

The real fix's tests cannot judge here. They want names and texts that nobody could guess from such an issue. So every case has its own
hidden test in `hidden/`, which checks only what the person who wrote the issue would see. It must pass, and so must every other test
module from before the fix, without the ones that the real fix itself had to change. No agent sees the hidden tests.

A case counts when its hidden test fails before the real fix, and everything passes after it. The workflow checks that first, without any
AI, and starts no agent when one case fails.

## Cases

`cases.json` names the commit before and the commit of each real fix. They were picked by hand from the small commits of the `rc-*` branches,
for a wrong behaviour that a user can notice. None was used before.

## Limits

- Ten cases from one repository, one run each. The real share could be far from the one measured.
- Claude wrote the issues and the hidden tests, and had read the real fixes. An issue can still say more than a real one would.
- A hidden test checks one scenario or a few. A change can pass it and still be wrong elsewhere, as cases 2 and 9 show. The other right
  changes were not read line by line.
- The repository is public. The agents have no network and no git history, but a later model may have read the fixes.
- Costs are Claude Code's own estimate.

## Modules left out of the grading

`test_tool_errors.py` (every case but 8) and `test_key_mode.py` (case 10) fail on the commit before the fix as well as after it:
a package in the installation imports `mcp.server.fastmcp`, which the pinned `mcp` no longer has. They are named in `left_out` in
`cases.json`. A change that breaks something only `test_key_mode.py` tests would not be seen in case 10, so that patch is also
read with this in mind.
