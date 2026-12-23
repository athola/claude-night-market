---
name: graduated-implementation
description: Pairs with guard_scope_ramp to widen the next increment only after the last is understood. Use when building a feature you must understand.
alwaysApply: false
category: workflow-methodology
tags:
- learning
- graduated-practice
- zone-of-proximal-development
- scope-ramp
- competence-gate
- automation-bias
dependencies: []
tools: []
usage_patterns:
- bounded-start
- competence-gated-ramp
- magenta-hand-fly-check
complexity: intermediate
estimated_tokens: 2300
modules:
- modules/advancement-gate.md
- modules/ramp-ledger.md
- modules/research-basis.md
role: library
---

> Start with the smallest slice you can fully understand. Earn the
> next notch by proving you understood the last one. Ambition that
> outruns understanding is how a fluent diff becomes an unverifiable
> one.

# Graduated Implementation

## Overview

The sibling skill `imbue:assisted-mastery` fades scaffolding as
competence grows. This skill ramps the other axis: the size of the
next increment, coupled to demonstrated understanding of the last one.
The target is the band where the human succeeds about 85% of the time
(Wilson et al. 2019). [research-basis.md](modules/research-basis.md)
carries the evidence and the cross-domain gate designs.

The risk it guards is that a large one-shot change cannot be reviewed
by someone who did not watch it get built, and automation bias makes
that person trust it when it is wrong (Perry et al. 2023).

## The Numbers the Hook Uses

`hooks/guard_scope_ramp.py`, with constants in
`hooks/shared/scope_ramp.py`:

| Setting | Value |
|---------|-------|
| Start rung (`RUNG_START`) | 40 added lines |
| One notch (`RAMP_FACTOR`) | 1.5x the current rung |
| Ceiling (`RUNG_CAP`) | 200 added lines |
| Risk tier divisor | GREEN and YELLOW 1, RED 2, CRITICAL 4 |
| Ramp token | `.imbue/ramp-ok`, consumed on the next increment |
| Ledger | `.imbue/ramp-ledger.jsonl` |

## The Three Practices

### 1. Start at the smallest intentional increment

Pick the smallest slice that is a real, end-to-end step and stop
there. The start rung is a change a human can read and explain in one
sitting. The hook flags an increment that jumps past the current rung.
It skips prose and data files with these suffixes:
`.md`, `.rst`, `.txt`, `.adoc`, `.json`, `.jsonl`, `.yaml`, `.yml`,
`.toml`, `.csv`, `.lock`, `.svg`. Every other file counts, and so does
a RED or CRITICAL file whatever its suffix.

### 2. Ramp a notch only on demonstrated understanding

The next increment may be more ambitious only after the prior one's
understanding is demonstrated and recorded. The check is sized to
blast radius, the [advancement gate](modules/advancement-gate.md):

- **Low-stakes increment**: ramp on an evidence gate. The prior
  slice has green tests and a recorded tradeoff (what was chosen,
  what was rejected, why).
- **High-stakes increment** (auth, migrations, money, infra,
  crypto): ramp only when the human explains the prior diff
  unaided. This is the magenta hand-fly check. If they cannot
  explain it, the rung drops rather than rises.

Recording the demonstration mints a ramp token (`touch
.imbue/ramp-ok`), which the hook consumes to widen the rung one
notch. You ramp by proving you understood the last slice. Each
notch is appended to the
[ramp ledger](modules/ramp-ledger.md) so a reviewer can later audit
that the demonstration was real, not rubber-stamped.

### 3. Hold the 85% band in both directions

Advancing too fast is one failure. Never advancing is the other.

- Below the band (the human is lost, the slice was too big): hold,
  shrink the increment, re-scaffold. Do not ramp.
- In the band (clean demonstration, some genuine effort): ramp one
  notch.
- Above the band (the human clears it trivially, repeatedly): ramp
  faster, because drilling a mastered skill is over-practice (Cen &
  Koedinger 2007).

## When To Use

- An agent is building a feature across more than one increment and
  the human will maintain or be accountable for it.
- The work touches an unfamiliar subsystem or a high-stakes path.
- The human is building skill in the area, and the work is not a
  throwaway.

## When NOT To Use

- A single bounded edit, a trivial reversible change, or generated and
  vendored code, where a ramp is ceremony that trains people to ignore
  the gate
- You already understand the change and need evidence it works (use
  `imbue:proof-of-work`)

## Constraints

- Start with one slice. A whole thing built at once cannot be reviewed
  by someone who did not watch it get built.
- Passing tests show completion. They do not show understanding.
- The producer does not grade its own readiness. Understanding is
  demonstrated and recorded, not self-certified.
- A bigger increment is faster to write and slower to verify.

## Related Skills

- `imbue:assisted-mastery`: fades scaffolding as competence grows.
  This skill ramps challenge. Two directions, one axis.
- `imbue:proof-of-work`: the evidence half of the low-stakes gate.
- `imbue:scope-guard`: bounds the branch, and this skill bounds
  the increment within it.
- `leyline:risk-classification`: the stakes tier that selects which
  gate (evidence vs explanation) applies.
- `leyline:decision-journal`: the durable home for the recorded
  tradeoff that mints a ramp token.

## Exit Criteria

- [ ] The first increment was at or under the start rung (40 added
      lines, less on a RED or CRITICAL path), or the hook's warning
      for it is answered in the ledger.
- [ ] Each ramp to a more ambitious increment was preceded by a
      recorded demonstration of the prior increment (a tradeoff
      entry and, for high-stakes paths, the human explaining the
      diff unaided).
- [ ] The stakes tier was used to choose the evidence gate vs the
      explanation gate, not defaulted silently.
- [ ] An increment that put the human below the understanding band
      triggered a hold and a smaller next slice, not a ramp.
