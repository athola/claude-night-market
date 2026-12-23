---
name: model-routing
description: >-
  Route pipeline steps to appropriate model tiers
  based on task complexity and cost efficiency.
parent_skill: egregore:summon-playbook
category: orchestration
estimated_tokens: 180
---

# Model Routing Module

Selects the appropriate model tier for each pipeline step
based on task complexity, cost efficiency, and runtime
feedback signals. Production teams overwhelmingly use
multiple models (LangChain survey: 75%+), and different
models excel at different stages. This module formalizes
that practice for egregore.

## Model Tier Definitions

| Tier | Example (Claude) | Strengths | Cost |
|------|------------------|-----------|------|
| Lightweight | Haiku | Fast parsing, validation, simple classification | Lowest |
| Standard | Sonnet | Code review, documentation, test generation | Medium |
| Deep | Opus | Architecture decisions, complex reasoning, creative work | High |
| Frontier | Fable | Long-horizon work where Deep has measurably fallen short | Highest |

The examples are Claude models, the default host. Any
provider's small, mid-size and large models fill the same
tiers. At Claude list input prices, Standard costs half of
Deep and Frontier costs twice Deep. Lightweight costs 1/40
of Deep on prompts under 100k tokens and 1/8 above, because
Haiku 5.5 is priced by prompt length. Other providers'
ratios differ, so check them before you rely on the table.
These ratios inform the default routing table below.

No pipeline step defaults to Frontier, and neither
escalation nor fallback reaches it. It exists so this
module and `docs/agent-model-matrix.md` share one tier
vocabulary, and a work item reaches it only through a
manual override.

## Pipeline Step Routing

Each step has a default tier chosen by matching the
cognitive demands of the task to model strengths.

| Pipeline Stage | Step | Default Tier | Rationale |
|----------------|------|--------------|-----------|
| INTAKE | parse | Lightweight | Structured extraction, no creativity needed |
| INTAKE | validate | Lightweight | Schema validation, binary decisions |
| INTAKE | prioritize | Standard | Requires judgment but not deep reasoning |
| BUILD | brainstorm | Deep | Creative divergent thinking |
| BUILD | specify | Deep | Requirements analysis, edge case discovery |
| BUILD | blueprint | Deep | Architecture decisions, dependency ordering |
| BUILD | execute | Deep | Code generation, complex implementation |
| QUALITY | code-review | Standard | Pattern matching, rule application |
| QUALITY | unbloat | Standard | Detection and removal, not creation |
| QUALITY | code-refinement | Standard | Improvement within existing patterns |
| QUALITY | update-tests | Standard | Test generation follows implementation |
| QUALITY | update-docs | Standard | Documentation follows implementation |
| SHIP | prepare-pr | Standard | Summarization and formatting |
| SHIP | pr-review | Standard | Review against criteria |
| SHIP | fix-pr | Deep | Addressing subtle review feedback |
| SHIP | merge | Lightweight | Mechanical merge operation |

With this routing, roughly half the pipeline runs below
Deep tier, producing an estimated 40% cost reduction
compared to running every step at Deep tier.

## Dynamic Tier Adjustment

The default routing table is a starting point. Two
signals can shift the tier at runtime:

1. **Step failure**: if a step fails at its default tier,
   retry at one tier higher. Lightweight becomes Standard,
   Standard becomes Deep.
2. **Manual override**: a `model_override` field in the
   manifest work item config forces a specific tier for
   any step, bypassing all other logic.

Adjustment priority (highest wins): manual override,
step failure escalation, default table.

## Cost Tracking

The orchestrator tracks token usage per step and tier
in `.egregore/model-usage.json`:

```json
{
  "wrk-001": {
    "intake/parse": {
      "tier": "lightweight",
      "tokens_in": 1200,
      "tokens_out": 350
    },
    "build/execute": {
      "tier": "deep",
      "tokens_in": 45000,
      "tokens_out": 12000
    }
  }
}
```

The completion summary includes a cost efficiency report
comparing actual spend against the baseline of running
every step at Deep tier.

## Integration with Egregore Budget

The budget module already tracks token windows and rate
limits. Model routing complements it by reducing the
token spend that counts against that budget:

- Lightweight steps consume between 1/40 and 1/8 of the
  budget that Deep steps would at Claude prices, depending
  on prompt length.
- Standard steps consume roughly 1/2.
- The budget module's `estimated_tokens_used` field
  should weight by tier when model routing is active.

## Agent Model Selection

When the orchestrator spawns specialist agents, each
agent uses a tier matched to its role:

| Agent | Default Tier | Rationale |
|-------|--------------|-----------|
| reviewer | Standard | Pattern matching against review criteria |
| documenter | Standard | Follows implementation, no original design |
| tester | Standard | Test generation from existing code |

Override with a `model` field in the agent's frontmatter.
If the frontmatter specifies a model, that takes
precedence over the routing table.

## Fallback Protocol

When the specified tier is unavailable (rate limit hit,
quota exhausted, API error):

1. Try one tier higher. Standard falls back to Deep.
   Lightweight falls back to Standard.
2. If the higher tier is also unavailable, try the
   remaining tier. Lightweight tries Standard, then Deep.
3. If all tiers are exhausted, queue the step for retry
   after the budget module's cooldown period.
4. Never downgrade from Deep to a lower tier on fallback.
   Deep is selected for tasks requiring that level of
   reasoning, and a weaker model risks incorrect output
   that costs more to fix than waiting for availability.

The fallback decision is recorded in the manifest via
`manifest.py decide <item-id> --step <step> --chose <tier>
--why <reason>`, naming the chosen fallback tier and why the
original tier was unavailable.
