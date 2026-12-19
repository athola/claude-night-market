---
name: plan-before-large-dispatch
enabled: true
event: prompt
action: warn
conditions:
  - field: user_prompt
    operator: regex_match
    pattern: (?i)(audit|analyze|research|review|comprehensive|deep.?dive|full.?scan|evaluate).*(codebase|plugin|skill|architecture|system|repo)
---

**Plan mode required for large agent dispatch!**

Tasks involving codebase-wide analysis, audits, or
research across the codebase typically require 4+
parallel agents. Before dispatching:

**MUST get user alignment first.** There are two
compliant paths, and the second one did not exist when
this rule was written:

1. `EnterPlanMode`: design the agent strategy, specify
   the agent roster, the scope per agent and the output
   contract, and get approval before launching agents.
2. A **Workflow script**. The script is the plan, in a
   form that executes. It carries its own user gate: a
   workflow only runs when the user asks for one, by
   name or with the `ultracode` keyword. That gate
   still forces the alignment this rule exists to
   force.

Pick path 2 when the shape is known before the work
(fan out, verify, synthesize, migrate a list). Pick
path 1 when the roster has to adapt to what the first
agents find.

**What the script provides, that the plan asks for:**

| This rule demands | A workflow provides |
|-------------------|---------------------|
| Agent roster | the `agent()` calls |
| Scope per agent | each call's prompt |
| Output contract | `schema`, validated at the tool-call layer, with model retry on mismatch |
| Result integration | the script body |
| Failure strategy | failed agents return `null`; a throwing stage drops that item |
| Worktree isolation decision | `isolation: "worktree"` per agent |

Results also stay in script variables rather than in
the session, which is the direct answer to the context
overflow this rule was written to prevent.

**Constraints that come with path 2:**

- Never start a workflow unasked. A quoted tip is not
  a request.
- A workflow's subagents inherit the tool allowlist
  and take their permission mode by the ordinary
  subagent rules, so the session's mode decides it.
  Measured on CLI 2.1.241, before the docs said so.
  One workflow, one agent, one edited line in a
  scratch directory:
  run from a manual-mode session it raised an
  ordinary permission prompt both times and left the
  file unchanged until approved, and run from an
  accept-edits session it prompted for nothing and
  finished in five seconds. So scope subagent prompts
  on the assumption that edits land without review in
  an `auto` or `accept edits` session, and do not
  expect a manual-mode session to carry a long
  fan-out to the end unattended.
- The `ultracode` keyword does not fire from headless
  routes (`-p`, SDK without a human-origin stamp,
  scheduled prompts, webhooks). Nothing in egregore or
  a night run starts one implicitly.
- A script has no filesystem and no shell. A workflow
  may find, rank and structure. It cannot be the step
  that proves a test passed.
- No module loading. Work needing a library belongs
  inside an agent's task, because a script containing
  `import()` fails before the run starts.

Full analysis, with the source for each claim:
`reports/dynamic-workflows-integration-2026-08-23.md`
(machine-local because `reports/` is gitignored).

**The spend posture is pinned, not inherited:**

`.claude/settings.json` sets `workflowSizeGuideline`
to `medium`, which asks for fewer than 10 agents when
Claude writes a workflow. CLI 2.1.271 lowered
`medium` from 15 to 10 and made `small` the default on
Pro plans, so the pin also keeps a Pro contributor's
workflows the size everyone else's are. It does
change one thing: a
guideline you choose replaces the default 25-agent
threshold on the advisory `Large workflow` warning.
That warning fires here at 10 rather than 25, unless an environment
override or a server-side gate moves it again. The pin is written
down so a change to the default cannot silently resize
the workflows this repo ships, whose agent counts were
sized against it. The key needs Claude Code
v2.1.219 or later. Before that the effective
guideline is `unrestricted`.

This much is verified rather than read: on CLI
2.1.241 the harness parses this repo's
`.claude/settings.json`, recognizes the key, and
rejects any value outside the four named above.
Feeding it a fifth prints `Invalid settings` naming
the file and the key.
`tests/test_workflow_spend_posture.py` replays that
check when `claude` is on PATH. CI does not install
the CLI, so there the replay skips and only the
allowed-value test runs. What the guideline then does to the model's
sizing is documented, not measured here.

Two things follow from pinning it in a settings file:

- A settings file takes precedence over `/config`,
  and the `/config` row is hidden while one supplies
  a value. `/config workflowSizeGuideline=small` will
  not take while this file sets the key. Among
  settings files this key resolves local over
  project, measured by giving
  `.claude/settings.local.json` and
  `.claude/settings.json` different values and
  reading back which one reached the model.
- The guideline is advice to the model, not a cap.
  The runtime bounds are what actually hold: up to
  16 concurrent agents, fewer on fewer CPUs, and
  1,000 per run.

**What this file does not set, and why:**

Project settings may bound what a workflow spends.
They may not enable the capability that does the
spending. `workflowSizeGuideline` is pinned because
it bounds. `enableWorkflows`, `disableWorkflows` and
`ultracode` switch a billable feature on or off for
everyone who clones the repo. That choice stays with
the person, not the checkout.

`ultracode` is the one that matters most. It would
have Claude plan a workflow for every substantive
task, which is the unasked start the first constraint
above forbids. CLI 2.1.241 does not validate the key,
and an unrecognized key is dropped without an error.
Setting it would be honored or ignored silently, with
no signal either way. The test is what notices.

One consequence to know before you go looking: the
docs say that when workflows are off, the bundled
workflow commands become unavailable, and the ones
this repo ships presumably go with them. A
contributor whose plan has workflows off will not see
`/pensive:unified-review` or its siblings. Turning
them on belongs in their `/config`, not in this
file.

The guideline sizes a run before it starts. Nothing
in it measures what a run cost. Pair it with
`Skill(conserve:agent-expenditure)` afterward.

**Prefer tiered audit over full-codebase dispatch:**

- Default to Tier 1 (git history) first
- Escalate to Tier 2 (targeted areas) only for flagged
  modules
- Tier 3 (full codebase) requires explicit user approval
- Reference: `pensive:tiered-audit` skill

**Agent Dispatch Plan template:**

| # | Agent | Model | Scope | Output Contract |
|---|-------|-------|-------|-----------------|
| 1 | type | model | what it investigates | required_sections, min_evidence, strictness |

**Every dispatch MUST include an output contract:**

```yaml
output_contract:
  required_sections: [summary, findings, evidence]
  min_evidence_count: 3
  strictness: normal  # strict / normal / lenient
```

Agents without contracts will not have their output
validated. See `imbue:proof-of-work/modules/output-contracts`
for the full schema and templates.

**Worktree isolation decision:**

- Agents modifying **overlapping files**: use
  `isolation: "worktree"` for ALL of them
- Agents modifying **disjoint files**: skip isolation
- **Never mix** worktree and direct agents on the
  same file set (silent data loss)
- After dispatch: verify with `git worktree list`
  and `git diff --stat`

Reference: `do-issue-playbook/modules/parallel-execution.md`
(Worktree Isolation section)

**Why this rule exists:**

- 4+ agents without a plan -> lost observability,
  context overflow, wasted compute
- Research agents produce large outputs ->
  continuation agents lose state
- Without user alignment, agents may investigate
  the wrong dimensions
- Without output contracts, agents cut corners and
  produce unverifiable findings
- Agents can delete files and fail to recreate
  replacements (verify outputs exist)

**Threshold:** 1-3 agents can dispatch directly.
4+ agents require plan mode.

**References:**

- `plugins/sanctum/skills/do-issue-playbook/modules/parallel-execution.md`
- `plugins/imbue/skills/proof-of-work/modules/output-contracts.md`
- `plugins/pensive/skills/tiered-audit/SKILL.md`
