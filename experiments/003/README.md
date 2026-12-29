# Experiment 3: is triage worth a station of its own?

Status: ready to run, no results yet.

The coder may already answer `needs_info` or `no_change` by itself. So the question is not whether an agent can stop a bad issue, but
whether a short look before the coder stops it as well, for less money, and without stopping a real bug.

20 issues, none of them labelled for the agent. `cases.json` says what we want for each and why:

- 10 real bugs, the issues of experiments 1 and 2 on the commit before their fix. Wanted: `go`.
- 3 of the same issues on the commit after the fix. Wanted: `no_change`.
- 7 written by Claude for this experiment: two about behaviour the docs call intended, a question, a complaint without details, a choice
  only the owner can make, a task far too big, and one that contradicts itself.

Triage gets all 20. The coder gets only the 10 it should stop; experiment 1 shows what it does with the others.

## Limits

One run for each issue, one repository, and Claude wrote the bad issues, so they may be easier than real ones.
