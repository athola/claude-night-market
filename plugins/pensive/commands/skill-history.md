---
name: skill-history
description: View recent skill executions with full context and error details.
---

# Skill Execution History

List recent skill executions, newest first, from the logs abstract's skill
hooks write.

## Usage

Run the script with the arguments the user gave and present its output:

```bash
cd "${CLAUDE_PLUGIN_ROOT}" && python3 -m scripts.skill_history [options]
```

| Option | Effect |
|--------|--------|
| `--plugin <name>` | One plugin's skills |
| `--skill <plugin:skill>` | One skill |
| `--last <window>` | Runs in the last `30m`, `24h`, `7d` and so on |
| `--failures-only` | Failed runs only |
| `--context` | Add the session id and tool input |
| `--limit <n>` | Text lines to print, 50 by default |
| `--format json` | Every matching entry as JSON, unlimited |
| `--log-dir <dir>` | Another log store |

Each text line shows the time, the skill, `ok` or `FAIL`, the load time
and any error. Test, dogfood and fixture sessions are skipped.

## What an entry records

An entry is written when the Skill tool call returns. The duration spans
loading `SKILL.md`, and `FAIL` means the Skill call errored. A run the
hooks could not time shows `untimed`. `/skill-review` explains these
measurements and reports stability.

## Examples

```bash
# Recent failures, with the session they came from
python3 -m scripts.skill_history --failures-only --last 24h --context

# Run counts per skill over a week
python3 -m scripts.skill_history --last 7d --format json \
  | jq 'group_by(.skill) | map({skill: .[0].skill, count: length})'

# Every skill one session ran
python3 -m scripts.skill_history --format json \
  | jq '.[] | select(.context.session_id == "abc123")'
```

## Data source

`~/.claude/skills/logs/<plugin>/<skill>/<date>.jsonl`, one JSON object
per line, written by abstract's `skill_execution_logger.py`.
`CLAUDE_CONFIG_DIR` or `CLAUDE_HOME` moves the root. Day files older than
the `--last` window are skipped unread.

## Related commands

| Command | Plugin | Use when |
|---------|--------|----------|
| `skill-review` | pensive | Judging overall health and stability |
| `skill-logs` | memory-palace | Raw log access, export or cleanup |
