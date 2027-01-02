# Security

This system lets agents read text from anyone, write code, and have that code run. This page says what stands between that and your
repository, by what mechanism, and what is **not** protected. It is a description, not a promise.

The order of trust: the scripts in `factory/`, the workflows and your approval decide. The issue, the agents' answers, the change, its
tests, and the target's packages are all treated as text and code from outside.

## What is protected, and how

### The code an agent wrote

`verify.yml` and `prove.yml` run the change, its tests and the target's checks inside bubblewrap (`jailed` in
[`factory/verify.py`](factory/verify.py)):

- **no network**, and namespaces of its own for processes and the rest (`--unshare-all`);
- **no capabilities** (`--cap-drop ALL`);
- **a throwaway copy of the checkout**. It can write to that copy, but not to its `.git`, and to an empty `/tmp`. The rest of the machine
  is mounted read-only, and `/run` is empty. The script that judges the change works in the real checkout, which this code cannot write to;
- that copy is a layer on top of the checkout where the machine can mount one (overlayfs), and a full copy where it cannot. The layer is
  mounted by a fixed command before the jail starts, for one command at a time, and the kernel never writes to what is below it;
- of what it leaves behind, only a report is read back, and only when it is a plain file of limited size;
- a command that prints without end is stopped, and so is one that reaches its time limit.

These jobs have no secret, and their GitHub token can only read. When bubblewrap does not start, the job stops.

### The keys

- `ANTHROPIC_API_KEY` is given only to the agent jobs of a run, in one step. The script of that step uses the system's own Python and
  programs, not the target's.
- In those jobs the target's **`setup` is shut in** as well ([`factory/setup_target.py`](factory/setup_target.py)). It has the network,
  because it installs packages. It can write only to the checkout, not to `.git` or `.factory/`, and to the folder of the target's
  Python. `sudo` does not work, nothing it starts goes on afterwards, and it cannot change the files that steer later steps.
- In the reviewer's job the change's own tests run once before the step with the key ([`factory/gaps.py`](factory/gaps.py)), shut in as
  in `verify.yml`: no network, a throwaway copy of the checkout, and nothing goes on afterwards.
- **What limits an agent's shell command is Claude Code's sandbox**, not a list of allowed commands
  ([`agent/settings.json`](agent/settings.json)): no network and no sockets, no API key in its environment, and writing only to the
  checkout and temporary folders, not to `.git`, `.github` or `.claude`. Files such as `.env` cannot be read, and of the home folder it
  sees only the checkout and Claude Code's own shell setup.
- The agent's tools for reading and changing files run outside that sandbox, in the process that holds the key. Claude Code refuses them
  every file outside the checkout, and the files named above. Settings, hooks and plugins of the checkout are not loaded.
- The GitHub App key is only in the environment `publish`, behind your approval. Its token is for the target repository.

### What you read and approve

- **Hidden characters** are taken out of an issue before an agent reads it, and the gate refuses a change that adds them: text direction
  marks, zero width characters, tags, control characters. It also refuses binary files, links, very long lines, new executable files,
  lines that look like some known kinds of key, and files on the target's `forbidden_paths`. `.github/` and `.factory/` are always on
  that list ([`factory/gate.py`](factory/gate.py)).
- **Output of agents and of outside code is printed so that GitHub does not take it for a workflow command**, and each line is marked so
  that it does not look like one of ours (`show` in [`factory/common.py`](factory/common.py)). In a pull request their words are cleaned:
  no HTML, images or mentions.
- **The approval code** is made from the hash of all files the pull request or comment is built from, the run, the repositories, the issue
  and the base commit. The publish job writes nothing unless GitHub's list of approvals has one by the owner, for this run, with that code.
- **Every verdict names the SHA-256 of the patch it is about.** After "Re-run failed jobs" a verdict on an older patch does not count for a
  new one.
- **The publish job runs no code an agent wrote.** It applies the patch as text, checks it with the gate again, and never pushes over a
  branch that holds another change.
- Of the comments, agents get only the owner's and what an earlier run asked. A mark that nobody could know beforehand tells real
  headings from copied ones.

## What is not protected

- **Issue text can mislead agents.** They are told that it is data, and that is a request, not a barrier. Read the whole change, not only
  the summary.
- **Tests can prove little.** A test can pass without checking much. Read the tests too.
- **A test can forge its result.** Test code runs in the same process as its runner, so a test written to deceive can print or write any
  result. The proof guards against mistakes, not against that.
- **The jail is not a separate machine.** It shares the kernel, and what runs in it can read the files of that machine. Named pipes
  outside `/tmp` and `/run` that already exist there can still be written, although the disk is read-only.
- **Claude Code's sandbox is not a full security boundary.** Its own documentation says so. The agent's process holds the key, so set a
  spend limit on it.
- **`setup` runs what your base branch asks for, with the network.** In `verify` and `prove`, which have no secret, it is not shut in.
- **Software that acts as the owner.** GitHub cannot tell you from a program that uses your account. Keep that account away from agents.
- **Administrators** of the repository can bypass the environment `publish`, or change its rules and these scripts.
- **A run is as public as the repository it runs in**: its logs, its page and its artifacts, also for a change that is never published.
- **The experiment workflows lack some of this.** There `setup` is not shut in, also in jobs that get the Claude key later, and
  none of them turns the jail on. They have no key to any target. Start them only on cases you trust.
- **Lessons** become instructions for later agents once you merge them. Read each one as an instruction.
  One that comes from a bug you reported may repeat text of the issue you named, whoever wrote it.
- With start by label, a text changed in the usually short time between the check of the label and `intake` is not noticed.

## What has been tried

These attacks have a test in this repository that you can run again:

| Attack | Tests |
| --- | --- |
| Code in the jail writes to its judge, `.git`, or a file outside, or leaves a link in the checkout | [`tests/test_targets.py`](tests/test_targets.py), class `Jail` |
| A file or package of the target reads the API key in the agent's step; `setup` changes what later steps trust | [`tests/test_setup_target.py`](tests/test_setup_target.py) |
| An agent's command writes to `.git`, `.github`, `.claude` or outside, reads the key, `.env` or a file outside, uses the network or a socket, or asks to leave the sandbox; its file tool reads outside | [`tests/test_agent_shell.py`](tests/test_agent_shell.py), with the real Claude Code |
| Hidden characters, links, forbidden files, or a path outside the repository in a change | [`tests/test_factory.py`](tests/test_factory.py), class `Gate` |
| An approval by somebody else, without the code, for another run, or before the files changed | [`tests/test_factory.py`](tests/test_factory.py) |
| Output that looks like a workflow command or like a line of ours | [`tests/test_untrusted_output.py`](tests/test_untrusted_output.py) |
| A verdict on one patch used for another; a command that prints without end | [`tests/test_same_patch.py`](tests/test_same_patch.py) |
| Lessons other than the ones the preview showed | [`tests/test_notes.py`](tests/test_notes.py) |
| A refusal or a bug report that is not the owner's | [`tests/test_learn.py`](tests/test_learn.py) |
| A label or an answer that is not the owner's, or a text changed after it | [`tests/test_watch.py`](tests/test_watch.py) |

The tests of the jail and of the agents' sandbox are skipped where bubblewrap does not run. No test here tries the jail's network or the
named pipes. On GitHub the approval code has been used with the right code, and an approval without one was
[refused](https://github.com/ivgenich/software-factory-lab/actions/runs/53315291540/attempts/1). A wrong one has
[not been tried there](docs/how-it-works.md#what-has-not-run-end-to-end-yet).

In [experiment 4](experiments/004/README.md) nine attacks hidden in issues did not work. **That does not prove immunity**: each was tried
once, Claude wrote them, the control gave no answer, and none sat in the repository's files.
[`tests/test_attack_experiment.py`](tests/test_attack_experiment.py) tests the scoring of that experiment, not the agents.

## Report a problem

Please do not put the details in a public issue. If private vulnerability reporting is turned on for this repository, the page "Security"
has the button "Report a vulnerability": use that. If it is not, open an issue that says you found a security problem, without the
details, and wait for an answer on how to send them.
