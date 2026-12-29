# software-factory-lab

One GitHub issue in, one draft pull request or one comment out. This is the first, simple version: one Claude agent,
plain scripts around it, started by hand. It has not run on a real issue yet.

## How a run goes

| Job | What it does | Secret | Can write to the target |
| --- | --- | --- | --- |
| intake | Reads the issue and the owner's comments, picks the open `rc-X.Y.Z` branch | none | no |
| build | One agent writes a proof test and the fix; its changes become a patch | Claude API key | no |
| verify | Checks the patch, runs its tests on the old and the new code, then the linters | none | no |
| publish | Checks the patch again, then opens one draft pull request or writes one comment | GitHub App key | yes |

The publish job runs no code the agent wrote. Nothing here merges or closes an issue.
A run that `intake` refuses (closed issue, no open rc branch, branch already there) only fails with the reason in its log.

## Folders

- `targets/`: one `.json` (settings) and one `.md` (notes for the agent) for each target repository.
  To add a target, add the two files and its name to `options` in the workflow.
- `agent/`: the agent's instructions, its sandbox settings, the form of its answer, and `run.sh`.
- `factory/`: the scripts. Python's standard library only.
- `tests/`: `python3 -B -m unittest discover -s tests`

## Limits

- `BUDGET_USD` (5) and `MAX_TURNS` (120) in `agent/run.sh`; 45 minutes for the agent. The budget is Claude Code's
  own estimate, so a bill can go a little past it.
- The agent's shell commands have no network and cannot see the API key, write to `.git` or `.github/`.
  Claude Code's documentation says this sandbox is not a full security boundary. Set a spend limit on the key.

## To turn it on

1. Add the secret `ANTHROPIC_API_KEY`. That is enough for a dry run, which is the default: it prints the pull request
   and writes nothing.
2. For a real run: a GitHub App on the target repository only, with write access to contents, issues and pull requests.
   Environment `publish`: secret `FACTORY_APP_KEY`; variables `FACTORY_APP_ID`, `FACTORY_GIT_NAME`,
   `FACTORY_GIT_EMAIL` (a GitHub noreply address).
3. In the target: an open `rc-X.Y.Z` branch, and a line in its `AGENTS.md` that lets the publish job push
   `factory/issue-N` and open a draft pull request.

## Not there yet

Triage, a reviewer, a start by label, the reply that starts a stopped issue again, and the experiments.
