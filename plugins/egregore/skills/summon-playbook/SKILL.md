---
name: summon-playbook
description: Autonomous orchestrator for manifest work items through the development lifecycle. Use when running egregore to process a backlog automatically.
alwaysApply: false
category: orchestration
tags:
  - autonomous
  - pipeline
  - orchestrator
  - mission
dependencies:
  - attune:project-brainstorming
  - attune:project-specification
  - attune:project-planning
  - attune:project-execution
  - pensive:code-refinement
  - conserve:bloat-detector
  - sanctum:pr-prep
  - sanctum:pr-review-playbook
  - sanctum:commit-messages
  - conserve:clear-context
tools: []
progressive_loading: true
modules:
  - modules/pipeline.md
  - modules/budget.md
  - modules/intake.md
  - modules/decisions.md
  - modules/model-routing.md
role: entrypoint
---

# Summon

## Overview

Summon is the egregore orchestration loop.
It reads the manifest (`.egregore/manifest.json`), selects
the next active work item, maps the current pipeline step to
a specialist skill, and invokes that skill.
After each step it advances the pipeline, checks context and
token budgets, and repeats until all items are completed or
the budget is exhausted.

The orchestrator never re-implements phase logic.
Each pipeline step delegates to an existing skill via
`Skill()` calls.
Summon only manages state transitions, retries, and budget
guards.

Under an agent other than Claude Code, set
`CLAUDE_PLUGIN_ROOT` to the egregore plugin directory before
running the commands below. That is the directory two levels
above the one holding this file. Claude Code sets it for you.

Such an agent also has no `Skill()` loader, so read each
`plugin:name` here and in the other skills as a file. The
plugin is at `${CLAUDE_PLUGIN_ROOT}/../<plugin>` in a checkout
and at `${CLAUDE_PLUGIN_ROOT}/../../<plugin>/<version>` when
installed. Inside it, read the first of these that exists:

1. `skills/<name>/SKILL.md`
2. `skills/<name>-playbook/SKILL.md`
3. `commands/<name>.md`

For example, `pensive:unified-review` is a Claude Code
workflow, and its steps are in the `unified-review-playbook`
skill.

## When To Use

- Processing one or more work items through the full
  intake-build-quality-ship pipeline.
- Resuming an interrupted egregore session (manifest already
  exists with active items).
- Running autonomously under a watchdog that relaunches on
  exit.

## When NOT To Use

- Running a single skill in isolation (call the skill
  directly instead).
- Exploratory work where the pipeline does not apply.
- When human review is needed before every step (use manual
  skill invocations).

## Launching the Orchestrator

**Always launch the orchestrator agent in the FOREGROUND.**
Do not use `run_in_background: true`. The main session
becomes the egregore: it blocks on the orchestrator agent
until the egregore finishes or is dismissed.

```
Agent(
  subagent_type: "egregore:orchestrator",
  prompt: "<context about work items and current state>",
  run_in_background: false   // Required
)
```

If you launch the orchestrator in the background, the main
session will have nothing to do and will stop. This defeats
the entire purpose of the egregore. The stop hook cannot
prevent this because background agents are detached.

### The unattended night run

The orchestrator above is an agent inside a session. The night
run is the other entry point: a plain process a watchdog can
restart, for hours no session is guaranteed to last. It walks
one handed-off item (gate, walk, proof). It exits with the
gate's own code (1 to 4) when the item is refused and nothing
ran, and with 5 when the walk broke after it started:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/night_run.py" \
  --item-dir .egregore/handoff/<item> --root .
```

Nothing inside a session starts it. Run it by hand or from a
scheduler you configure. The watchdog from
`/egregore:install-watchdog` does not start it: that watchdog
relaunches an agent session (`claude -p` by default) that
invokes this skill. See
`modules/budget.md` for why the cooldown path differs.

## Manifest Mode

When no manifest exists yet, create one from the summon
arguments. `init` writes the run mode for you:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/manifest.py" init \
  --prompt "Refactor the auth module" --issue 42
```

Add `--bounded --window 2d` for a bounded run.

Before launching the orchestrator, ensure the manifest has
the correct run mode:

- **Default (no `--bounded` flag)**: set `"indefinite": true`
  in the manifest. The egregore will scan for new work after
  completing all items and run until dismissed.
- **With `--bounded` flag**: set `"mode": "bounded"` in the
  manifest. The egregore stops after all items are completed
  or failed.

If the manifest already exists and has `"mode": "bounded"`
but the user did NOT pass `--bounded`, update the manifest
to `"indefinite": true` before launching.

After launching, do NOT produce any summary, status table,
or "what's happening" output. The orchestrator IS the
session now. Let it run.

## Orchestration Loop

Follow these steps exactly.
Each iteration processes one pipeline step for one work item.

### 1. Load state

```
manifest  = Read(".egregore/manifest.json")
config    = Read(".egregore/config.json")
budget    = Read(".egregore/budget.json")
```

If `manifest.json` does not exist, stop with an error:
"No manifest found. Create it with `manifest.py init`."

The manifest commands below are
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/manifest.py" <command>`.
Each one loads the manifest, applies one change, saves it and
prints JSON.

### 2. Pick the next work item

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/manifest.py" next
```

It resumes a `paused` or `pending` item (left by
`/egregore:dismiss`) when no item is `active`. If it prints
`null`, all work is done.
Save the manifest, report completion, and exit.

### 3. Map current step to a skill

Look up `item.pipeline_stage` and `item.pipeline_step` in the
Pipeline-to-Skill Mapping table below.
Determine the skill name or action to invoke.

### 4. Invoke the skill

Call `Skill()` or execute the mapped action.
Pass any required context (branch name, issue ref, etc.)
from the work item.

### 5. Handle the result

**On success:**

- Run `manifest.py advance <item-id>`. It moves to the next
  step, resets `attempts` to 0 and saves the manifest.

**On failure:**

- Run `manifest.py fail <item-id> --reason "<reason>"`.
- If the printed `attempts` is below `max_attempts`, retry
  the same step on the next iteration.
- If the printed `status` is `"failed"`, alert the overseer
  and move to the next work item.

### 6. Check context budget

Estimate context window usage.
If usage exceeds 80%:

1. Save the manifest to disk.
2. Write a continuation note to
   `.egregore/continuation.json` with the current item ID,
   stage, and step.
3. Invoke `Skill(conserve:clear-context)`.
4. The watchdog or caller will relaunch a fresh session that
   resumes from the saved state.

### 7. Check token budget

If the last skill call returned a rate limit error:

1. Record the rate limit in `budget.json` via
   `budget.record_rate_limit(cooldown_minutes)`.
2. Save `budget.json`.
3. Alert the overseer with `notify.py --event rate_limit
   --detail "<reset time>"`. It prints the alert and posts
   nothing unless the environment sets
   `EGREGORE_ALERTS_SEND=1`.
4. **Schedule in-session recovery** (attended sessions
   only): use `CronCreate` for a one-shot resume at the
   cooldown expiry. Its jobs live only in the running
   session, so this works only when that session is still
   alive and idle when the window renews.
5. **Otherwise exit gracefully**, which is the default for
   an unattended run. The watchdog reads the recorded
   cooldown and relaunches after the window renews. Call
   `window.plan_resume()` rather than choosing by hand.

### 8. Repeat

Go back to step 2.
Continue until all items are completed, all items are failed,
or a budget limit is reached.

## Pipeline-to-Skill Mapping

| Stage | Step | Skill/Action |
|-------|------|--------------|
| intake | parse | Parse prompt or fetch issue via `gh issue view` |
| intake | validate | Validate requirements are specific enough to act on |
| intake | prioritize | Order by complexity (single item = skip) |
| build | brainstorm | `Skill(attune:project-brainstorming)` |
| build | specify | `Skill(attune:project-specification)` |
| build | blueprint | `Skill(attune:project-planning)` |
| build | execute | `Skill(attune:project-execution)` |
| quality | code-review | `Skill(pensive:code-refinement)` |
| quality | unbloat | `Skill(conserve:bloat-detector)` |
| quality | code-refinement | `Skill(pensive:code-refinement)` |
| quality | update-tests | `Skill(sanctum:test-updates)` |
| quality | update-docs | `Skill(sanctum:doc-updates)` |
| ship | prepare-pr | `Skill(sanctum:pr-prep)` |
| ship | pr-review | `Skill(sanctum:pr-review-playbook)` |
| ship | fix-pr | Apply review fixes |
| ship | merge | `gh pr merge` (if auto_merge enabled) |

The intake stage steps (parse, validate, prioritize) are
handled inline by the orchestrator.
See `modules/intake.md` for details.

### Delegation Inside the Loop

The build and quality stages delegate execution by default through
`Skill(conjure:delegation-core)`.
An unattended loop is where the default earns most: nobody is present to
notice that an external CLI was available and unused.

The orchestrator does not decide per task.
It invokes the mapped skill, and that skill applies the delegation
posture with its own Keep Local clauses.

A `providers_exhausted` result is not a step failure.
The orchestrator must not retry the step or mark the work item failed on
it. The skill hands the work to a session-model subagent, per
`Skill(attune:project-execution)` module `subagent-fallback.md`, and the
pipeline advances.
Treating it as a failure would burn the retry budget on a machine where
nothing is broken.

To run the egregore with no external models, export
`CONJURE_DELEGATION=off` in the environment that launches it.

## Context Overflow Protocol

The orchestrator runs inside a finite context window.
To avoid losing state when the window fills:

1. **Monitor usage.** After each skill invocation, estimate
   how much of the context window has been consumed.
2. **At 80% capacity**, trigger a context save:
   - Persist the full manifest to disk.
   - Write `.egregore/continuation.json` with a snapshot of
     the current position.
   - Invoke `Skill(conserve:clear-context)`.
3. **On relaunch**, load `continuation.json` and resume from
   the saved position. The manifest on disk is the source of
   truth for pipeline progress.
4. **Increment** `manifest.continuation_count` each time a
   context-overflow handoff occurs.

This protocol ensures zero lost progress across context
boundaries.

## Progress Monitoring & Self-Healing (2.1.71+)

After loading state (step 1), schedule a recurring heartbeat
that both reports status and recovers stalled pipelines:

```
CronCreate(
  cron: "*/5 * * * *",
  prompt: "Check .egregore/manifest.json. If there are pending or active items that are not being processed, resume the orchestration loop by invoking Skill(egregore:summon-playbook). Otherwise, report status via /egregore:status.",
  recurring: true
)
```

This serves two purposes:

1. **Visibility**: emits a status summary every 5 minutes
   so autonomous runs are observable.
2. **Self-healing**: if a user prompt, context compaction,
   or unexpected error breaks the orchestration loop, the
   next heartbeat detects stalled items and re-enters the
   pipeline automatically.

Both depend on the session staying alive: a recurring job
also lives only in the session that created it, and it fires
only while the REPL is idle. Recurring jobs auto-expire after
7 days, firing one last time before they are deleted, so a
run longer than a week needs the heartbeat rescheduled.

`durable: true` does not persist the job across restarts.
The parameter is accepted, but the tool's description says
it "has no effect" and that durable persistence is not
available. Use `CronDelete` to cancel a job early, and the
watchdog for anything that must survive the session.

## Token Budget Protocol

Egregore sessions consume API tokens across a budget window
(default: 5 hours).
The budget protocol prevents runaway spending:

1. **Before each skill call**, check `budget.json` for an
   active cooldown. If `is_in_cooldown(budget)` returns
   true, exit and let the watchdog retry later.
2. **On rate limit error**, record the event via
   `budget.record_rate_limit(cooldown_minutes)`.
   The cooldown duration equals the API retry-after header
   plus `config.budget.cooldown_padding_minutes`.
3. **Save and exit.** Write `budget.json`, alert the
   overseer, and exit with code 0.
4. **The watchdog** checks `budget.json` before relaunching.
   It will not start a new session until the cooldown
   expires.

See `modules/budget.md` for the full calculation and state
schema.

## Failure Handling

Each work item allows up to `max_attempts` retries per step
(default: 3, configurable in `config.json`).

- **Retry**: If a step fails and `attempts < max_attempts`,
  the orchestrator retries the same step on the next
  iteration. The manifest is saved between retries.
- **Mark failed**: If `attempts >= max_attempts`, the item
  status changes to `"failed"` and `failure_reason` is set.
  The orchestrator moves to the next active item.
- **Alert**: On failure, run `notify.py --event
  pipeline_failure --item <id> --step <step>`. It delivers
  through the configured channel only when
  `EGREGORE_ALERTS_SEND=1` is set, and prints a dry run
  otherwise.
- **Never block**: The orchestrator must never wait for human
  input. If a step requires clarification, record a decision
  (see `modules/decisions.md`) and proceed with the best
  available option.

## Module Reference

- **pipeline.md**: Stage and step definitions, transition
  rules, idempotency guarantees.
- **budget.md**: Token window management, rate limit
  detection, cooldown calculation, graceful shutdown.
- **intake.md**: Work item parsing for prompts and GitHub
  issues, brainstorm skip logic.
- **decisions.md**: Autonomous decision-making framework,
  decision log format, examples.

## Exit Criteria

- [ ] `.egregore/manifest.json` is read successfully before the
      orchestration loop starts; if absent, skill halts with "No
      manifest found. Create it with `manifest.py init`."
- [ ] Each completed pipeline step advances `item.pipeline_stage`
      in the manifest and the manifest is saved to disk
- [ ] Context at 80% triggers write of `.egregore/continuation.json`
      with current item ID, stage, and step before handoff
- [ ] On rate limit error, `budget.json` is updated with cooldown
      duration before the session exits with code 0
- [ ] When all items are completed or failed, orchestrator exits
      with a completion report listing item statuses
