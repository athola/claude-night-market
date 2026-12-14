---
name: pipeline
description: Pipeline stage and step definitions with transition rules
category: orchestration
---

# Pipeline Module

Defines the four stages of the egregore pipeline, their
steps, transition rules, and idempotency guarantees.

## Stages and Steps

The pipeline has four stages, executed in fixed order.
Each stage contains ordered steps that run sequentially.

### 1. Intake

Parse the input, validate it, and prioritize across
multiple items.

| Step | Purpose |
|------|---------|
| parse | Extract requirements from prompt text or GitHub issue |
| validate | Confirm requirements are specific enough to act on |
| prioritize | Order items by complexity (single item = skip this step) |

### 2. Build

Transform requirements into working code through the
attune project lifecycle.

| Step | Purpose |
|------|---------|
| brainstorm | Explore approaches and constraints |
| specify | Produce a formal specification document |
| blueprint | Create an implementation plan with task breakdown |
| execute | Implement the plan, writing code and tests |

### 3. Quality

Review, refine, and verify the implementation.

| Step | Purpose |
|------|---------|
| code-review | First-pass review for correctness and style |
| unbloat | Detect and remove unnecessary code or files |
| code-refinement | Apply review feedback and polish |
| update-tests | Add or fix tests to match implementation |
| update-docs | Update documentation to reflect changes |

### 4. Ship

Prepare, review, and merge the pull request.

| Step | Purpose |
|------|---------|
| prepare-pr | Create the PR with title, body, and labels |
| pr-review | Run automated PR review checks |
| fix-pr | Apply fixes from the PR review |
| merge | Merge the PR (requires `auto_merge: true` in config) |

## Driving the Pipeline

The steps run one at a time, in the order of the tables above.
`scripts/manifest.py` holds that order (`PIPELINE`) and moves a
work item through it. Each command loads
`.egregore/manifest.json`, applies one change, saves the file
and prints JSON:

```bash
M="${CLAUDE_PLUGIN_ROOT}/scripts/manifest.py"
python3 "$M" next                      # next active item, or null
python3 "$M" advance wrk_001           # step passed
python3 "$M" fail wrk_001 --reason "tests red"
python3 "$M" decide wrk_001 --step code-review --chose pass --why "clean"
```

Keys the script does not model, such as the run mode, are
written back unchanged.

To add a quality step, add its name to `PIPELINE["quality"]`
in `manifest.py` and a row to the routing table in
`skills/quality-gate/SKILL.md`.

## Transition Rules

A work item advances through the pipeline via
`manifest.py advance <item-id>`.
The transition logic follows these rules:

1. **Within a stage**: move to the next step in the list.
   Reset `attempts` to 0.
2. **Across stages**: when the last step of a stage
   completes, move to the first step of the next stage.
   Reset `attempts` to 0.
3. **Pipeline complete**: when the last step of the last
   stage (ship/merge) completes, set `item.status` to
   `"completed"`.
4. **No backward movement**: the pipeline only moves
   forward. If a step needs rework, it retries in place
   up to `max_attempts`.

## Step Skipping

Certain steps can be skipped based on configuration or
context:

- **brainstorm**: skipped when `config.pipeline
  .skip_brainstorm_for_issues` is `true` and the source is
  a GitHub issue (the issue body is the brainstorm
  output).
- **prioritize**: skipped when there is only one work item.
- **merge**: skipped when `config.pipeline.auto_merge` is
  `false`. The PR remains open for human review. It is also
  held open when `config.pipeline.completion_integrity` is
  `true` (opt-in), regardless of `auto_merge`.

When a step is skipped, `manifest.py advance` runs immediately
without invoking any skill.

### Completion Integrity (opt-in)

Default OFF: the pipeline advances as described above and the
loop runs indefinitely. When `config.pipeline
.completion_integrity` is `true`, a quality-stage verdict of
`fix-required` is treated as a step failure (see the
`egregore:quality-gate` skill), so an item cannot reach
`completed` with unresolved blocking findings. This is the only
condition under which the quality gate blocks forward
transition; it never halts the overall loop, which continues
with the next active item.

## Idempotency Guarantees

Every step must be safe to retry without side effects.
The pipeline enforces idempotency through these mechanisms:

1. **State on disk**: the manifest is saved after every
   transition. If the process crashes mid-step, the same
   step will be retried on relaunch.
2. **Branch isolation**: each work item operates on its own
   git branch (`egregore/wrk-NNN-slug`). Partial work from
   a failed attempt remains on the branch and is visible
   to the retry.
3. **Attempt counter**: `item.attempts` tracks how many
   times the current step has been tried. Skills can read
   this value to adjust behavior on retries (e.g., using a
   simpler approach on attempt 2).
4. **No destructive resets**: retrying a step never reverts
   work from previous steps. The retry operates on whatever
   state the branch is in.
5. **PR deduplication**: the prepare-pr step checks for an
   existing open PR on the work item branch before creating
   a new one. If a PR exists, it updates the existing PR
   instead.
