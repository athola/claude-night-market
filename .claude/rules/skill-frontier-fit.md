---
paths:
  - "plugins/*/skills/**"
  - "plugins/*/agents/**"
  - "plugins/*/commands/**"
  - ".claude/skills/**"
---

**A skill earns its context with local facts.**

A frontier model already knows general practice. What it cannot derive
is this repository's paths, commands, thresholds and contracts. Write
those, and leave the route to the model, as
`.claude/rules/bounded-autonomy.md` describes.

**When adding or editing a skill:**

- Run `python3 plugins/abstract/scripts/scaffolding_audit.py <skill dir>`
  before and after. Act on a `rewrite`, `fold` or `unrouted` verdict, or
  explain in the PR why the skill stays as it is.
- Pressure prose cannot grow. `scripts/check_scaffolding_drift.py` runs at
  pre-commit and fails when a skill gains hits over
  `scripts/scaffolding_pressure_baseline.json`. A new skill is allowed
  none. After rewriting a skill, lower its entry with `--update`.
- A new description adds always-on words, and
  `tests/test_listing_word_budget.py` caps them. Trim another description
  to pay for it.

**When citing a benchmark for or against skills:** meet the bar in
`plugins/abstract/skills/scaffolding-audit/modules/benchmark-evidence.md`.
Until a benchmark shows that this repository's skills raise or lower
task success, make no outcome claim. `benchmarks/live_ab/PREREG.md` is the
run that could settle it.

Full method: `Skill(abstract:scaffolding-audit)`.
