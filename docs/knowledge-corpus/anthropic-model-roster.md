---
id: anthropic-model-roster
title: Anthropic Model Roster, Pricing, and Context Windows
maturity: growing
importance_score: 77
routing_type: both
tags:
  - anthropic
  - models
  - pricing
  - tiering
  - context-window
  - budget
sources:
  - https://platform.claude.com/docs/en/about-claude/models/overview
  - https://platform.claude.com/docs/en/about-claude/pricing
related_artifacts:
  - .claude/upstream-baseline.json
  - docs/agent-model-matrix.md
  - plugins/phantom/src/phantom/cost.py
  - .claude/skills/night-market-model-and-harness-updates/SKILL.md
last_updated: 2026-12-13
---

## Synopsis

Capability does not track price linearly across the roster, and tier
names do not tell you where a model sits. This entry is the lookup
table that settles both questions: which model to reach for, and what
it costs when you do.

Verified against the models overview on 2026-11-13. Refresh through
`Skill(night-market-model-and-harness-updates)`, which reads the card
as a mandatory source.

## Current roster

| Tier | API ID | In / Out per MTok | Context | Max out | Latency |
|------|--------|-------------------|---------|---------|---------|
| Frontier | `claude-fable-5-2` | $8 / $40 | 1M | 128k | Moderate |
| Deep | `claude-opus-5-5` | $4 / $20 | 1M | 128k | Moderate |
| Standard | `claude-sonnet-5-5` | $2 / $10 | 1M | 128k | Fast |
| Lightweight | `claude-haiku-5-5` | $0.10 / $0.50 up to 100K, $0.50 / $2.50 above | 1M | 128k | Fastest |

Cache reads cost 10% of the input rate, except Fable 5.2 at 2.5% and
Opus 5.5 and Sonnet 5.5 at 5%. Default API effort is `high` on Fable
5.2 and Sonnet 5.5 and `medium` on Opus 5.5 and Haiku 5.5.

Claude Code made each the default in its tier as it shipped: Fable 5.1
in 2.1.257, Opus 5.5 in 2.1.280, Sonnet 5.5 in 2.1.284, and Fable 5.2
(released 2026-11-09) in 2.1.321. Agent frontmatter pins the tier
alias (`opus`, `sonnet`, `fable`, `haiku`), which moved with them.

## What the card settles that the name does not

**Fable is the top tier, not a creative tier.** Claude Fable 5 was
described as Anthropic's most capable widely released model, built for
long-running agents. It costs twice Opus 5 and runs slower. Reading the
name alone leads to the opposite conclusion, and this repo made exactly
that error: Fable was first placed as a Creative tier at roughly Sonnet
cost, then corrected once the card was read.

**Mythos is not available.** Claude Mythos 5 shares Fable 5's specs and
pricing but is invitation-only under Project Glasswing. It is not a
Claude Code tier and belongs in no local vocabulary.

**Every current model has a 1M context and 128k max output.** Haiku 5.5
closed the gap Haiku 4.5 left at 200k and 64k. Its price is tiered by
prompt length, so a flat budget row has to pick one tier.

**Opus 5.5 defaults to `medium` effort**, one step below Opus 5. An
agent that pins `effort: high` on `opus` now raises it above the
default.

## Deprecation watch

| Model | Status |
|-------|--------|
| `claude-haiku-4-5-20251001` | Legacy, still callable. Its not-sooner-than date of 2026-10-15 has passed with no retirement date set |
| `claude-opus-4-1-20250805` | Retired 2026-08-05, calls return 404 |
| Fable 5.1 and Fable 5 ($10 / $50), Opus 5 ($5 / $25), Sonnet 5 ($2 / $10) | Legacy, still callable |
| `claude-opus-4-5-20251101` | Deprecated 2026-11-23, retires 2027-01-22. Replacement `claude-opus-5-5` |
| `claude-sonnet-4-5-20250929` | Retired 2026-11-30 on the Claude API, still served on Bedrock `bedrock-runtime`. Replacement `claude-sonnet-5-5` |
| Opus 4.8, 4.7, 4.6 and Sonnet 4.6 | Legacy, still callable |

Dates from
https://platform.claude.com/docs/en/about-claude/model-deprecations,
read 2026-12-13. Both retirements cover the undated alias as well.

Haiku 4.5 can retire on short notice now. Code that names it rather
than `claude-haiku-5-5` should move first.

Sonnet 5's launch price of $2 / $10 became its standard price. The rise
to $3 / $15 scheduled for 2026-09-01 was cancelled (pricing page,
footnote 3), and the overview page lists no legacy prices.

Legacy Opus generations are $5 / $25, not the $15 / $75 that Opus 4.1
charged. Copying Opus 4.1's rate onto a newer Opus overstates cost
threefold, which is the error this repo's cost tracker carried. The
rate stays in the tracker's table because pricing a past run needs it.
What retired is the ability to call the model, not the record of what
it cost.

Computer use splits by generation. Fable 5.2, Mythos 5.2, and the 5.5
models accept only the `computer_toolset_20260801` client toolset and
return 400 for `computer_20251124`. Opus 5 and Sonnet 5 are the newest
models that still take the older tool, which is why phantom's loop stays
on Sonnet 5
(https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool).

## Why a budget guard needs this table

`CostTracker.budget_exceeded` compares cumulative spend to a limit, so
an unpriced model is billed at whatever the fallback says. A fallback
set to Sonnet's rate understates Fable by 3.3x, and the run passes its
budget long before the guard notices. The fallback is now set to the
highest current rate so the guard fails toward stopping early.

## Open questions this does not answer

- Which tiers Claude Code exposes as agent frontmatter aliases. The
  card describes API availability, and the two sets differ: Mythos is
  callable by API and absent from Claude Code.
- What each effort level costs in practice. The card names the default,
  not the token multiplier per level.
- How quickly the roster turns over. This snapshot ages whenever a
  model ships, and nothing here signals that on its own.

## Displaces

- The `~10x` relative cost figure previously carried for `opus` in
  `docs/agent-model-matrix.md`, now restated from the card as 5x.
- The `$15 / $75` rate on `claude-opus-4-6` in
  `plugins/phantom/src/phantom/cost.py`.
