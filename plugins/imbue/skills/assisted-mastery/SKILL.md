---
name: assisted-mastery
description: Shows assumptions, rejected alternatives, and tradeoffs, then fades help. Use when a human must maintain or learn agent-written code.
alwaysApply: false
category: workflow-methodology
tags:
- learning
- assistance-dilemma
- visible-reasoning
- tradeoffs
- skill-retention
- automation-bias
dependencies: []
tools: []
usage_patterns:
- visible-reasoning
- mode-selection
- assistance-fading
complexity: intermediate
estimated_tokens: 2200
modules:
- modules/modes-and-fading.md
- modules/tradeoff-ledger.md
- modules/research-basis.md
role: entrypoint
---

> A finished diff hides the thinking that produced it. The
> thinking is what the human needs to keep. Show the work, surface
> the choices, and hand back the parts worth struggling with.

# Assisted Mastery

## Overview

The same help that speeds the output erodes the judgment needed to
verify it, and help that suits a novice hinders an expert, so it has to
fade as competence grows (the assistance dilemma and the expertise
reversal effect). Automation bias makes the gap expensive: developers
with an AI assistant wrote less secure code while believing it more
secure (Perry et al. 2023). The studies and the six workflow principles
are in [research-basis.md](modules/research-basis.md).

The skill does not slow throughput work. It makes the reasoning a
deliverable alongside the code, puts tradeoffs in front of the human
before a design is locked, and lets the human choose how much of the
work to keep.

## The Three Practices

### 1. Make the reasoning visible

For any non-trivial change, emit the reasoning alongside the diff,
sized to the blast radius:

- **Assumptions**: what the change takes for granted about the
  codebase, inputs, and environment.
- **Alternatives considered**: the two or three approaches that
  were viable, and why each was rejected.
- **Ramifications**: what this design makes easy later, what it
  makes hard, and what would have to change to reverse it.

A high-blast-radius change with no stated reasoning is incomplete:
nobody can supervise or learn from reasoning they cannot see.

### 2. Surface tradeoffs before choosing

State the decision, the options, and the axis each option wins on,
then make the call and say why. Record consequential decisions in the
[tradeoff ledger](modules/tradeoff-ledger.md) so the human can
challenge the reasoning now and audit it later. A decision that should
outlive the session goes to `docs/tradeoffs.md` through
`leyline:decision-journal`.

### 3. Choose the mode, and fade it

Pick the assistance mode deliberately per task, and reduce it over
time on skills the human is building. See
[modes-and-fading.md](modules/modes-and-fading.md):

- **Explain mode**: the agent narrates the reasoning and the human
  writes the load-bearing code. Builds judgment. Use on
  unfamiliar territory, high-stakes paths, and skills the human
  wants to own.
- **Produce mode**: the agent writes, the human reviews. Maximizes
  throughput. Use on boilerplate, well-understood patterns, and
  reversible low-stakes work.

Default to produce mode for commodity work and explain mode where
understanding is the point. As the human's competence on a given
area grows, fade from produce toward explain to manual: permanent
scaffolding is the failure mode.

## When To Use

- An agent produced code the human will have to maintain, review,
  or be accountable for.
- The change touches an unfamiliar subsystem or a high-stakes path
  (auth, migrations, money, concurrency).
- A design decision has more than one defensible answer.
- The human is trying to build skill in the area while shipping.

## When NOT To Use

- Trivial, reversible, well-understood edits whose reasoning is
  self-evident, where a ledger entry is ceremony

- You only need the change shipped and verified (use
  `imbue:proof-of-work`)
- Deciding whether to build it at all (use `imbue:scope-guard`)

## Constraints

- State why a diff is correct. Without the reason it is a guess that
  happened to pass.
- On work the human must own, the explanation is part of the
  deliverable.
- Name the alternatives dismissed, because a reader who sees only the
  winner cannot judge it.
- Help that never fades builds dependence.

## Related Skills

- `imbue:graduated-implementation`: the other direction of the same
  axis. This skill fades scaffolding, and that one ramps the ambition
  of the next increment as understanding is demonstrated.
- `imbue:proof-of-work`: evidence that the code works. This skill
  adds evidence that the human understands it.
- `imbue:rigorous-reasoning`: anti-sycophancy when evaluating the
  agent's stated tradeoffs rather than deferring to them.
- `imbue:karpathy-principles`: think-first and simplicity, the
  pre-implementation companion to visible reasoning.
- `leyline:decision-journal`: the durable home for tradeoff-ledger
  entries that outlive the session.
- `leyline:risk-classification`: choosing the automation tier from
  the task's risk, the input to mode selection.

## Exit Criteria

- [ ] Non-trivial changes ship with stated assumptions,
      alternatives considered, and ramifications, sized to blast
      radius.
- [ ] At least one consequential design decision in the session is
      recorded with its rejected alternatives.
- [ ] The assistance mode (explain or produce) was chosen
      deliberately and stated, not defaulted to "produce" silently.
- [ ] On a repeat task in an area the human is building skill in, the
      mode is one step more manual than last time (produce, explain,
      manual), or the reply says why it is not.
