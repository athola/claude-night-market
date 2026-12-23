---
name: scaffolding-audit
description: 'Audit whether skills earn their context on frontier models, and weigh skill benchmarks. Use when pruning skills or reading a skill benchmark.'
category: skill-management
alwaysApply: false
tools: []
modules:
- modules/benchmark-evidence.md
---

# Scaffolding Audit

## Overview

A skill is worth loading when it carries something a frontier model
cannot derive: this repository's paths, commands, thresholds and
contracts. Process prose, pressure phrasing and restated general practice
cost context every session and, on current evidence, buy no measured
improvement. This skill measures the first kind and flags the second.

It answers two questions:

1. **Does this skill earn its context?** A deterministic scan, below.
2. **Does a benchmark show that skills help or hurt?** The evidence bar
   in `modules/benchmark-evidence.md`.

## Measure

Run from the repository root. The script reads only, prints JSON, and
always exits 0.

```bash
python3 plugins/abstract/scripts/scaffolding_audit.py --summary plugins/
python3 plugins/abstract/scripts/scaffolding_audit.py plugins/imbue/skills/proof-of-work
```

Each row carries `description_words` (paid by every session),
`body_words` (paid on load), `local_facts` (paths, shell lines and
numbers), `pressure` (each hit with its file and body line) and
`inbound_refs` (files under `plugins/` and `.claude/` that name the
skill). The verdict is the first that applies:

| Verdict | Trigger | What to do |
|---------|---------|------------|
| `rewrite` | Any pressure hit | Restate as intent, constraints and exit criteria |
| `fold` | Fewer than 3 local facts | Merge into the skill that routes to it, or cut |
| `unrouted` | No inbound reference | Route to it from a command or skill, or cut |
| `keep` | None of the above | Leave it |

The pressure patterns are the forms that recast disagreement as bad
faith or narrate a fixed route, such as `caps_decree` (a rule stated in
capitals), `rationalization_table`, the all-caps intensifiers and
`cannot_be_overridden`. Naming a rule is not pressure, so a reference to
a rule by name does not count. The full list is `PRESSURE_PATTERNS` and
`CAPS_DECREE` in the script.

## When NOT To Use

- Scoring a skill's structure, tokens or triggers: use
  `Skill(abstract:skills-eval-playbook)`.
- Deciding whether a single new skill is worth writing: use
  `Skill(abstract:skill-authoring)`.

## Constraints

- A verdict is a prompt for a reader, not a deletion. Keep the contract
  a pressure section states (a gate command, an exit code, a required
  output) as one plain sentence when you rewrite it.
- Never weaken the hook or test that enforces a rule while rewriting its
  prose. In the night-market repository,
  `tests/test_hook_decisions_unchanged.py` must still pass.
- A `fold` can be wrong where the value is routing rather than content.
  The archetypes paradigm skills read as general practice, but
  generated projects reference them by name. Check inbound references
  before cutting.
- Pressure prose is a ratchet too. In the night-market repository,
  `scripts/check_scaffolding_drift.py` fails a commit that adds hits to
  a skill, and `--update` lowers the baseline after a rewrite.
- The listing is a ratchet. In the night-market repository,
  `tests/test_listing_word_budget.py` caps the always-on description
  words. A new skill pays for its description by trimming another.

## Exit Criteria

- [ ] `scaffolding_audit.py --summary` output is recorded for the target,
      before and after any change
- [ ] Every `rewrite` row is rewritten or listed with a reason it stays
- [ ] Every `fold` and `unrouted` row is folded, routed, cut, or listed
      with its inbound references as the reason to keep it
- [ ] `tests/test_listing_word_budget.py` and
      `tests/test_hook_decisions_unchanged.py` pass after the change
- [ ] Any claim that a change improves outcomes cites a result that
      meets the bar in `modules/benchmark-evidence.md`, or is not made
