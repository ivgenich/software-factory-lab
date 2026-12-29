# Experiment 3: is triage worth a station of its own?

Status: done on 29 December 2026, runs [52545703565](https://github.com/ivgenich/software-factory-lab/actions/runs/52545703565) (cases 1 to 13) and [52552700535](https://github.com/ivgenich/software-factory-lab/actions/runs/52552700535) (cases 14 to 20),
$3.11.

## Result

| Agent | Issues | Right decision | Cost | For each issue |
| --- | --- | --- | --- | --- |
| triage | 10 real bugs | 10 went through | $0.93 | $0.093 |
| triage | 10 to stop | 10 stopped, 9 for the wanted reason | $0.69 | $0.069 |
| coder | 10 to stop | 10 stopped, 10 for the wanted reason | $1.48 | $0.148 |

- The rule in `prediction.md` is met: no real bug stopped, as many of the others stopped as by the coder, and 47 % of the coder's cost,
  where the limit was 50 %. That is close: one or two dearer runs would have failed it.
- **Triage stops nothing the coder would not stop.** It costs money on every good issue and saves some on a bad one, so on these prices
  it pays for itself only when more than about 54 % of the issues are bad.
- The one other reason is case 20, an issue that contradicts itself. Triage said "nothing to change", because one half of the wish is
  already there, and named the contradiction too.
- The prediction was too low for both agents, and far too high on what the coder spends to stop an issue ($0.40).
- In the first run 14 jobs ended before any agent started: `cases.json` named the wrong Python for cases 14 to 20. They cost nothing and
  were run again after the repair.

It joins the line because the rule says so. On public issues started by a label it is also the only agent a junk issue meets, and it has
no edit tool.

## Set-up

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
