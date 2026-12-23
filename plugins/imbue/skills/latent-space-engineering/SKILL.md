---
name: latent-space-engineering
description: Frames agent dispatch prompts and instructions by intent, exemplar, or named register. Use when wording prompts for parallel review agents.
alwaysApply: false
category: methodology
tags:
  - prompt-engineering
  - agent-behavior
  - instruction-framing
  - style-transfer
  - review-optimization
progressive_loading: true
dependencies:
  hub: []
  modules:
    - modules/emotional-framing.md
    - modules/style-gene-transfer.md
    - modules/competitive-review.md
    - modules/named-register-invocation.md
    - modules/know-your-delegate.md
complexity: basic
estimated_tokens: 300
---
# Latent Space Engineering

How a dispatch prompt is framed, as distinct from what
information it packs (context engineering). Four
techniques, each with a module and a check.

## When To Use

- Composing agent dispatch prompts
- Writing skill instructions that guide behavior
- Dispatching 3+ parallel review agents
- Generating code or documentation that must match
  an existing style

## When NOT To Use

- Packing factual context (use context-optimization)
- A single-shot task whose prompt is one instruction

## Core Techniques

### 1. Emotional Framing

Replace pressure and reassurance alike with intent,
constraints with their reasons, and exit criteria, per
the night-market bounded-autonomy rule. Firm wording
stays on invariants only.

**Load module**: `modules/emotional-framing.md`

### 2. Style Gene Transfer

Inject exemplar code or prose into context before
requesting output. Agents reproduce stylistic
attributes from pre-loaded samples.

**Load module**: `modules/style-gene-transfer.md`

### 3. Competitive Review

Tell each of 3+ parallel reviewers that findings are
compared and ranked by evidence and severity. Two
reviewers get collaborative framing instead.

**Load module**: `modules/competitive-review.md`

### 4. Named Register Invocation

Name a published standard to pull a whole writing register
into output at a cost of one line. Cheaper than exemplar
injection and coarser, with a known mid-session decay.

**Load module**: `modules/named-register-invocation.md`

## Quick Reference

| Technique | When | Module |
|-----------|------|--------|
| Intent and constraint framing | Any agent prompt | emotional-framing |
| Style gene transfer | Code/doc generation | style-gene-transfer |
| Competitive review | 3+ parallel reviewers | competitive-review |
| Named register | Operator or procedural text | named-register-invocation |

## Writing for the Delegate

Framing shapes a delegate's output as much as it shapes a model's prose.
Before dispatching, establish what model the delegate runs, what tools it
has, and what project context it lacks, then write the prompt as a
proposal rather than a procedure.

See `modules/know-your-delegate.md`.

## Exit Criteria

- [ ] When a named register is invoked (for example ASD-STE100),
  a deterministic check verifies the register held, per
  `modules/named-register-invocation.md`
- [ ] Each dispatch prompt states the goal, the constraints with their
  reasons, and how the result is checked, per
  `modules/emotional-framing.md`
- [ ] Each urgency marker (MUST, NEVER, CRITICAL) in the prompt guards
  a trust boundary, credential, destructive command, or safety contract
- [ ] When generating code or docs to match an existing style, at
  least one exemplar sample is injected into context before the
  output is requested (style gene transfer applied)
- [ ] When 3+ parallel review agents are dispatched, each agent
  prompt includes a competitive framing element per
  `modules/competitive-review.md`
- [ ] Only the module for the technique in use is loaded
