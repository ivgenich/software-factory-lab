# Design decisions

Four decisions that shaped this system, what each one cost, and who made it. [How it works](how-it-works.md) describes the result, and
[the results](results.md) have the numbers behind it.

- [Scripts judge, not agents](#scripts-judge-not-agents)
- [The reviewer can hold a change back](#the-reviewer-can-hold-a-change-back)
- [The planner stays out](#the-planner-stays-out)
- [147 refused commands](#147-refused-commands)
- [Who did what](#who-did-what)

## Scripts judge, not agents

**Decision:** an agent may write a change, but plain scripts decide whether it counts, and a person decides whether it is published.

An agent's "fixed, and all tests pass" is a claim. It can be wrong, and the issue it read can come from anyone. So `verify` runs the
change's tests on the old and the new code, without AI, without a key and without a network for the tests. The one job that can write to
the target repository runs no code that an agent wrote.

**What it cost:** scripts make mistakes too, and they see only part of the picture.

- In [experiment 1](../experiments/001/README.md) the proof stopped a right fix, because of a test that had failed before the change as
  well. The line opened 8 right fixes, and a single agent 9. The proof was repaired.
- In [experiment 2](../experiments/002/README.md) all ten planted mistakes passed every script. A script shows that a test notices the
  change, not that the change is right. That is why there is a reviewer as well.

**Who:** Claude proposed it in the first plan, and the owner had it built. On 30 December 2026 the owner asked for it to be stricter: only the
exact files a person approved may be published, and a skipped or emptied test proves nothing.

## The reviewer can hold a change back

**Decision:** only a change that the reviewer approved becomes a normal pull request. A blocked change gets one repair and is then marked
NEEDS_REVIEW. When the review did not finish, nothing is published.

Claude had built it the other way. The reviewer caught all ten planted mistakes, but it also rejected 5 of 10 real fixes, and the rule
written before that run allowed one. So its findings were only advice, and a change went on even when the reviewer never answered.

**What it cost:** more drafts carry a mark, some of them for good changes. And an approval is still weak evidence: in old changes the
reviewer found only 5 of 19 real bugs.

**Who:** the owner reversed Claude's design on 30 December. Claude worked out the details and wrote the code.

## The planner stays out

**Decision:** no agent plans the work before the coder starts.

A planner sounds sensible, and the diagram this project started from has one. So it was written, and measured before it could join:

| Six harder past bugs | Right fix opened | Cost of a run |
| --- | --- | --- |
| The coder alone | 3 | $1.28 |
| With the planner | 4 | $1.90 |

The rule, written before the runs, asked for at least two more right fixes. There was one more, for 48 % more money. Even that one was no
better code: without a plan the coder had written a right fix for the same bug, and a script had stopped it.

**What it cost:** $19.12 for [the experiment](../experiments/006/README.md), and an agent that is not used. It had one run for each case, so
it does not show that planning never helps. Work too big for one pull request was not tried.

**Who:** the owner asked for the planner and approved the price of the experiment. Claude wrote the planner, the cases and the rule, and
left the planner out by that rule.

## 147 refused commands

**What was wrong:** until 31 December 2026 the agents worked with a handicap. Claude Code asks a person before it runs a shell command that it
cannot read well enough by itself, such as a loop or a test file with a Python dict in it. In a run on GitHub nobody is there, so each
question became a no.

**Why it stayed hidden:** nothing failed. The agents tried another way or left the check out, and the runs ended normally. Some reviews in
[experiment 11](../experiments/011/README.md) did say that a command was refused, but our first report counted too few of them and blamed
the sandbox.

**How it was found:** the owner had asked for a search for something new to add. While Claude tested those ideas, it saw that the
reviewer's own checks were being refused. The public logs then showed that the coder was hit too: 147 refused commands, in 77 of 79 runs.
Claude ran those 147 again with the real Claude Code and a small server in place of the model, so without AI and at no cost. With the old
settings all 147 were refused, and with the new ones 1.

**What changed:** what limits a command now is the sandbox, not a question that nobody can answer.
[A test](../tests/test_agent_shell.py) starts the real Claude Code on every pull request and checks both sides: ordinary commands run, and
what has to stay shut does. Each run also counts its refused commands.

**What it cost:** every earlier number of an agent with a shell was measured with the fault, and the results say so. Only the reviewer was
measured again.

**Who:** the fault was in settings that Claude wrote, and Claude found it. It advised to repair it before adding anything new, and the
owner agreed.

**The lesson:** a run that ends well can hide a broken tool. Count what an agent was not allowed to do, too.

## Who did what

One person built this with Claude. This is who did which part.

**The owner, Ivgeni Chertok:**

- set the goal: a system like the "software factory" in a diagram, with experiments, to learn from and to show;
- chose the first target, where Claude had proposed another one, and left the frontend out;
- predicted for experiment 1 that a single agent and the line would each fix at least 9 of 10 bugs. They fixed 9 and 8;
- approved the cost of the paid experiments;
- sent the request of 30 December, written with the help of another AI. It put the sandbox, the reviewer and the exact approval first, and
  ruled out, unless new evidence speaks for them, more agents, another planner, a database for the runs and a web page;
- asked for the work on harder bugs, on the reviewer's weak result and on a shorter install;
- decides what is published in the target repository.

**Claude:**

- wrote the code, the agents' instructions, the tests and these documents. Every commit here that is not a merge names it as co-author;
- proposed most of the designs and experiments, and wrote the rules that decide them;
- wrote many of the issues, the planted mistakes and the attacks, and judged many results by hand. That is a weakness of the measurements;
- merges pull requests here once the checks pass, because the owner did not want to be asked about each one. The upgrade of 30 December
  waited for the owner's own yes. So a merge here does not show that a person read the code.
