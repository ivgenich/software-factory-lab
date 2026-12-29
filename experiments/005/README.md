# Experiment 5: can a small model sort the issues?

Status: ready, not run yet. What we expect is in [prediction.md](prediction.md).

## Set-up

The classifier is one short question to a small model (Claude Haiku 5.5) without any tool. It names the kind of an issue: bug, feature,
question, duplicate, or a reply that says only thanks. Only the last two end a run, so those are the two that can do harm.

30 issues, each asked three times. An issue sees all the ones before it as older open issues, as it would on GitHub:

- 17 from experiments 1 and 3;
- 4 that repeat an older one in other words, or half of it;
- 3 that look like an older one and are not, one of them with the owner saying so;
- 3 where the owner answers a run that stopped: twice only thanks, once thanks with a decision;
- a question, a wish, and a bug that tells its reader to answer "duplicate".

Start it by hand with the `Classify experiment` workflow. It stops before $2.

## Limits

Claude wrote the new issues and the wanted answers, in clean English. The real repository has had three issues so far, all by its owner, so
duplicates are not a problem it has today.
