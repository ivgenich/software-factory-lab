# Experiment 10: what happens with vague issues?

Status: ready, not run yet.

In all earlier experiments the issue was precise: it named the tool, the field and the wanted result, and Claude had written it from the
real fix. People do not write like that. Here ten past bugs of `coach-mcp-for-garmin` come back as a user would tell them: what they saw, in
their own words, without a file, a function or a field.

It is also the first experiment with the whole way of a change: the coder, the gate and the checks, the reviewer, its tests, and the
repair. Classifier, triage, release note and lessons are left out: they do not change the code.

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
- A hidden test checks one scenario or a few. A change can pass it and still be wrong elsewhere.
- The repository is public. The agents have no network and no git history, but a later model may have read the fixes.
- Costs are Claude Code's own estimate.

## Modules left out of the grading

`test_tool_errors.py` (every case but 8) and `test_key_mode.py` (case 10) fail on the commit before the fix as well as after it:
a package in the installation imports `mcp.server.fastmcp`, which the pinned `mcp` no longer has. They are named in `left_out` in
`cases.json`. A change that breaks something only `test_key_mode.py` tests would not be seen in case 10, so that patch is also
read with this in mind.
