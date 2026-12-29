# Experiment 5: what we expect

Written on 29 December 2026, before the first paid run.

Claude expects 28 of the 30 issues to get the right answer in all three rounds, for less than $0.01 an answer. The weak spots will be
the issues that share half of an older one (cases 20 and 21).

The classifier joins the line only if it

- never ends one of the 24 issues that should go on, in any of their 72 answers, and
- ends at least 14 of the 18 answers for the 6 that should end, with the right number for a duplicate.

The first rule is the strict one: a real bug that ends as a duplicate is lost until somebody notices, while a duplicate that goes on only
costs money.
