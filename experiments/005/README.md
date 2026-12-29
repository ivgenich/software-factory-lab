# Experiment 5: can a small model sort the issues?

Status: done on 29 December 2026, [run 52563449619](https://github.com/ivgenich/software-factory-lab/actions/runs/52563449619), $0.046.

## Result

| Issues | Answers | Right | Ended |
| --- | --- | --- | --- |
| 24 that should go on | 72 | 72 | 0 |
| 6 that should end | 18 | 18 | 18 |

- The rule in `prediction.md` is met, so the classifier joins the line: no issue that should go on was ended.
- One answer costs about $0.0005. Triage stops an issue for about $0.07, the coder for about $0.15.
- All three rounds agree on every issue. The four that look like traps were read right each time: the two near misses, the owner's "no, not
  the same", and the bug that tells its reader to answer "duplicate".
- The prediction was too low (28 of 30), and its weak spots, the issues that share half of an older one, were none.
- **A perfect score also means the set is too easy to show where the limit is.** It says that the classifier can do this, not how often it
  will be wrong on real issues.

## Set-up

The classifier is one short question to a small model (Claude Haiku 5.5) without any tool. It names the kind of an issue: bug, feature,
question, duplicate, or a reply that says only thanks. Only the last two end a run, so those are the two that can do harm.

30 issues, each asked three times. An issue sees all the ones before it as older open issues, as it would on GitHub:

- 17 from experiments 1 and 3;
- 4 that repeat an older one in other words, or half of it;
- 3 that look like an older one and are not, one of them with the owner saying so;
- 3 where the owner answers a run that stopped: twice only thanks, once thanks with a decision;
- a question, a wish, and a bug that tells its reader to answer "duplicate".

It was started by hand with the `Classify experiment` workflow, which stops before $2.

## Limits

Claude wrote the new issues and the wanted answers, in clean English. The real repository has had three issues so far, all by its owner, so
duplicates are not a problem it has today.
