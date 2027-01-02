#!/usr/bin/env bash
# Run one agent in the target checkout. Usage: agent/run.sh TARGET REPO TASK ANSWER
# Needs ANTHROPIC_API_KEY. BUDGET_USD and MODEL can be set; the turn limit is a second brake.
# PROMPT=single gives the short prompt an experiment compares with, without the notes on the target.
# PROMPT=reviewer, triage or planner runs that agent: no edit tool, and their own answer forms.
# PROMPT=release-note and PROMPT=lessons can only read files: their task holds the change.
# PROMPT=classify has no tool at all, a small model, and does not get the notes or the rules.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
target=$1 repo=$2 task=$(realpath "$3")
answer=$(cd "$(dirname "$4")" && pwd)/$(basename "$4") # not there yet, and the realpath of macOS has no -m
# A target that runs the line in its own Actions keeps its settings in its own repository.
settings=${TARGET_DIR:-$here/../targets}
notes=$settings/$target.md lessons=$settings/$target.lessons.md
# This script holds the key. So: the system's own Python, which the target's packages cannot change, and -I, or a json.py
# that the agent leaves in the checkout would run here.
rules_file=$(/usr/bin/python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["rules_file"])' "$settings/$target.json")
prompt=${PROMPT:-coder}
schema=$here/result.schema.json tools=Bash,Read,Edit
edits=yes model=claude-opus-5-6
if [ "$prompt" = reviewer ] || [ "$prompt" = triage ] || [ "$prompt" = planner ]; then
	schema=$here/$prompt.schema.json tools=Bash,Read edits=no
elif [ "$prompt" = release-note ] || [ "$prompt" = lessons ]; then
	schema=$here/$prompt.schema.json tools=Read edits=no
elif [ "$prompt" = classify ]; then
	schema=$here/$prompt.schema.json tools="" edits=no model=claude-haiku-5-5
fi
rules=$(mktemp)
trap 'rm -f "$rules"' EXIT
{
	cat "$here/$prompt.md"
	if [ "$prompt" != single ] && [ "$prompt" != classify ] && [ "$prompt" != release-note ]; then
		echo
		cat "$notes"
		# What the owner accepted from the lessons agent.
		if [ -f "$lessons" ]; then echo && cat "$lessons"; fi
	fi
	if [ "$prompt" = coder ] || [ "$prompt" = triage ] || [ "$prompt" = planner ]; then
		printf '\n# The size of one change\n\n'
		/usr/bin/python3 -I -c 'import json, sys; t = json.load(open(sys.argv[1])); print("At most", t["max_files"], "files and", t["max_changed_lines"], "changed lines, with tests, docs and changelog. The gate refuses more.")' "$settings/$target.json"
	fi
	# The release note is for users: the rules for programmers would only cost money there.
	if [ "$prompt" != classify ] && [ "$prompt" != release-note ]; then
		printf '\n# The repository rules\n\n'
		cat "$repo/$rules_file"
	fi
} >"$rules"
cd "$repo"
# "Edit(./**)" would follow the agent's cd and refuse files outside that folder; "//" starts an absolute path.
root=$(pwd -P)
edit=() # used below as ${edit[@]+...}: for the bash 3.2 of macOS an empty array is an unset variable
if [ "$edits" = yes ]; then edit=(--allowedTools "Edit(/$root/**)"); fi
# --bare: no hooks, plugins, MCP servers or CLAUDE.md from the checkout. Its rules come in through $rules instead.
# --setting-sources user: the checkout's own .claude/settings.json is not read either.
# The names in STEP_FILES and OURS of factory/common.py: the agent runs the target's tests, and they must not see these.
hide=()
for name in GITHUB_ENV GITHUB_PATH GITHUB_OUTPUT GITHUB_STATE GITHUB_STEP_SUMMARY \
	TARGET TARGET_DIR ROLE PROMPT MODEL EFFORT BUDGET_USD MAX_TURNS FACTORY_JAIL CLAUDE_CODE_VERSION PYTHONPATH; do
	hide+=(-u "$name")
done
# What limits a shell command is the sandbox in settings.json. Without "allow" there, dontAsk also refuses what Claude Code
# cannot read well enough by itself, such as a test file with a Python dict in a here-document. The setting
# "blockReadsOutsideWorkingDirectories" does the same to "export X=$PWD", so "denyRead" hides the same folders instead.
code=0
env "${hide[@]}" claude --bare -p \
	--setting-sources user --settings "$here/settings.json" --strict-mcp-config \
	--tools "$tools" ${edit[@]+"${edit[@]}"} \
	--permission-mode dontAsk --permission-prompts none \
	--model "${MODEL:-$model}" --effort "${EFFORT:-medium}" \
	--max-budget-usd "${BUDGET_USD:-5}" --max-turns "${MAX_TURNS:-120}" \
	--append-system-prompt-file "$rules" \
	--output-format json --json-schema "$(cat "$schema")" \
	--no-session-persistence <"$task" >"$answer" || code=$?
echo "claude ended with $code"
# Why it failed, for the owner.
/usr/bin/python3 -I -B - "$answer" "$here/.." <<'PY'
import json, sys
sys.path.insert(0, sys.argv[2])
from factory.common import show
try:
    answer = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    answer = None
if not isinstance(answer, dict):
    answer = {"is_error": True, "result": "it left no readable answer"}
if answer.get("is_error", True) or answer.get("subtype") != "success":
    why = " ".join(str(answer.get("result") or answer.get("errors") or "no reason given").split())[:300]
    show(why, f"The agent failed: {answer.get('subtype')}, status {answer.get('api_error_status')}")
PY
