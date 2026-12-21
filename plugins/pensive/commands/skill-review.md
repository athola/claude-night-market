---
name: skill-review
description: Analyze skill execution metrics and identify unstable or underperforming skills.
---

# Skill Performance Review

Report per-skill execution metrics from the logs abstract's skill hooks
write, and name the skills whose recent runs fail.

## Usage

Run the script with the arguments the user gave and present its output:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/skill_review.py" [options]
```

| Option | Effect |
|--------|--------|
| (none) | Every skill, most executed first |
| `--plugin <name>` | One plugin's skills |
| `--skill <plugin:skill>` | One skill |
| `--unstable-only` | Skills with a stability gap above 0.3 |
| `--top <n>` | The `n` most executed skills |
| `--all-plugins` | One row per plugin |
| `--recommendations` | Group skills into critical, unstable, monitor and healthy |
| `--format json` | JSON for scripting |
| `--log-dir <dir>` | Another log store |

## What the numbers measure

Each entry is written when the Skill tool call returns. Read the report
with that in mind:

- **Outcome** is "failure" only when the Skill call itself errors. A skill
  that loads and is then followed badly still logs a success. A 100% success
  rate says only that the skill loads.
- **Load time** spans loading `SKILL.md`. It does not time the work the
  skill guides over the turns that follow, and it sits near 100 ms for
  every skill. Runs the hooks could not time are left out (#671).
- **Stability gap** is the shortfall from perfect of the worst five-run
  window over the last 20 runs, as defined in ADR-0006 and
  `abstract/hooks/shared/stability.py`. One stray failure scores 0.2.

| Gap | Band |
|-----|------|
| below 0.2 | healthy |
| 0.2 to 0.3 | monitor |
| above 0.3 | unstable |
| above 0.5 | critical |

Test, dogfood and fixture sessions are skipped. Fixture runs once wrote
into the live store (Discussion #654). If the homeostatic monitor flags a
skill this report calls healthy, its `.history.json` still holds those
runs. Commit `74ba4b7cf` added a one-shot script that rebuilds the history
from the logs. It was run and then removed, and `git show` recovers it.

## Data source

- Logs: `~/.claude/skills/logs/<plugin>/<skill>/<date>.jsonl`, written
  by abstract's `skill_execution_logger.py`. `CLAUDE_CONFIG_DIR` or
  `CLAUDE_HOME` moves the root.
- Skills invoked without a plugin prefix are logged as `unknown:<name>`.

## Related commands

| Command | Plugin | Description |
|---------|--------|-------------|
| `skill-logs` | memory-palace | View raw execution history and failures |
| `skill-history` | pensive | Recent executions with context |
| `skills-eval` | abstract | Static skill quality audit |
