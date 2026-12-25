---
name: session-routing
description: |
  Route work to parent context, subagents, or dedicated
  sessions based on complexity. Keeps single-area deep
  work in the parent thread; delegates multi-area work
  to subagents or sessions.
category: coordination
---

# Session Routing

Decide whether work should stay in the parent context,
use subagents, or run in dedicated sessions based on
the number of areas and the nature of the work.

## Routing Rules

| Condition | Route | Reason |
|-----------|-------|--------|
| Single area, deep work | Parent context | No coordination overhead; full context for reasoning and iteration |
| 1-3 areas, focused scope | Subagent | Low coordination overhead, parent context can handle results |
| 4+ areas | Dedicated sessions | Each area needs full context window, parallel subagents degrade |
| Codebase-wide | Sequential sessions | One area at a time, results accumulate in files |

## Decision Logic

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/agent_memory.py" route \
  plugins/imbue plugins/conserve
# subagent (2 areas, under the threshold of 4)
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/agent_memory.py" route --codebase-wide
# sequential
```

The script decides among subagent, dedicated session and sequential. The
parent-context route is a judgment about the conversation, so the table
above is what decides it.

## Parent Context Route

- Work stays in the main conversation thread
- No subagent overhead; full context available for
  reasoning, iteration, and follow-up questions
- Best when the task requires deep understanding of
  prior conversation or the user wants to steer
  decisions interactively
- Use when the user explicitly wants to avoid
  subagents or when the work is exploratory

## Subagent Route

- Standard subagent dispatch
- Each agent gets a tight scope prompt
- Results return through parent context
- Works well for 1-3 focused areas

## Dedicated Session Route

- Use agent teams (in Claude Code) or separate tmux panes
- Each session gets a full clean context window
- Coordinate via `.coordination/` files (see
  findings-format module)
- Parent reads only summaries for synthesis

## Sequential Route

- For codebase-wide operations
- Process one area at a time
- Each session completes before the next begins
- Results accumulate in `.coordination/agents/`
- Final synthesis session reads all findings

## Integration

- `scripts/agent_memory.py route` implements the decision logic
  (`decide_session_routing()` for Python callers)
- `${CLAUDE_PLUGIN_ROOT}/scripts/coordination_workspace.py`
  manages the `.coordination/` directory from the shell: `init`,
  `add-task <id> --agent <name>`, `set-status`, `pending`,
  `parse <findings.md>`, `archive`, and `fail --reason`.
  Run `init` first: every other command exits 1 and names
  the missing workspace. `set-status` on an unknown task id
  also exits 1 rather than reporting a transition that did
  not happen, and so does `add-task` with an id already in
  the manifest
- Integrates with `plan-before-large-dispatch` rule
  (4+ areas trigger plan mode)
- Area-specific context comes from each plugin's agent
  instructions file (such as CLAUDE.md or AGENTS.md)
  and skill descriptions
