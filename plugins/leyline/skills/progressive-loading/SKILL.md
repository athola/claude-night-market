---
name: progressive-loading
description: 'Loads hub-skill module files on demand: frontmatter, validators, MECWMonitor budgets. Use when wiring modules into a skill.'
alwaysApply: false
category: infrastructure
tags:
- progressive-disclosure
- context-management
- modularity
- token-optimization
dependencies:
- conserve:context-optimization
tools: []
complexity: intermediate
estimated_tokens: 700
---

# Progressive Loading

## Overview

The loading contract for a skill that keeps detail in `modules/`.
A hub SKILL.md states when each module applies, and the session reads
a module only when that condition holds. Nothing loads a module on its
own and nothing unloads one: a module costs its tokens from the read
onward, so the decision belongs before the read.

How to decide what goes in the hub and what becomes a module is
authoring work, covered by `Skill(abstract:modular-skills)`. This
skill covers what the repository checks once the split exists.

## When To Use

- Adding, renaming, or removing a module of a skill
- A validator reports a missing, orphaned, or over-budget module
- Choosing whether one more module read fits the context budget

## When NOT To Use

- Deciding how to split a skill into modules: use
  `Skill(abstract:modular-skills)`
- Reducing context pressure in a running session: use
  `Skill(conserve:context-optimization)`

## The Contract

A skill with modules carries these frontmatter fields:

```yaml
progressive_loading: true
estimated_tokens: 600        # the hub alone, an integer
modules:
- modules/<name>.md         # every file under modules/, once
```

The hub body then names each module with the condition that loads it:

```markdown
- Load `modules/<name>.md` when the task picks between strategies.
```

Some hubs write the reference as `@modules/<name>.md`.
`update_plugin_registrations.py` counts that form as a reference too.
Treat it as a pointer and read the file when its condition holds.

A module listed in frontmatter but never named in the body is
reachable by nobody, because a session reads the body and not the
list. `plugins/leyline/tests/unit/skills/test_skill_folds.py` asserts
this for leyline's folded skills.

## What Checks It

| Check | Where | Fails on |
|-------|-------|----------|
| Body reference resolves | `plugins/abstract/scripts/skill_validator.py` | a `modules/<name>.md` named in the body with no such file (error) |
| Hub budget | same, `MAX_ESTIMATED_TOKENS = 5000` | `estimated_tokens` not a positive integer (error), or above 5000 (warning) |
| Module size | same, `MAX_MODULE_LINES = 400` | a module over 400 lines or under 100 (warning) |
| Disk matches references | `plugins/sanctum/scripts/update_plugin_registrations.py` (`/sanctum:update-plugins`) | a module on disk that no file references (orphaned), or a reference with no file (missing) |
| Skill graph | `scripts/check_skill_graph_drift.py` | a dangling `Skill()` or dependency target, or more uncalled libraries than `scripts/skill_graph_baseline.json` allows |
| Listing cost | `plugins/abstract/scripts/validate_budget.py` and `tests/test_listing_word_budget.py` | a description over 160 characters, or listing words above the ratchet |

Run the validator on one skill with
`python3 plugins/abstract/scripts/skill_validator.py --path <skill-dir>/SKILL.md`.
The `plugins/` and `scripts/` paths in this table exist only in a
checkout of the marketplace repository. In an install that is not a
checkout, skip the scripted checks and say so, then check the
contract by hand: list `modules/`, and confirm each file appears in
the frontmatter list and in the body with its load condition.

The listing row is the cost that matters most. Every session pays for
each description before any work starts, and modules never appear in
that listing. Moving text from a hub into a module lowers what a
session pays when the skill loads. Shortening the description lowers
what every session pays.

## Budget Before a Read

`leyline.mecw.MECWMonitor` answers whether one more read fits:

```python
from leyline.mecw import MECWMonitor
from leyline.tokens import estimate_tokens

monitor = MECWMonitor()
monitor.track_usage(current_context_tokens)
cost = estimate_tokens([module_path])
can_load, reasons = monitor.can_handle_additional(cost)
```

Read the module only when `can_load` is true. Otherwise `reasons`
names the threshold the read would cross. `estimate_tokens` uses
tiktoken when it is installed and a size heuristic when it is not.

## Exit Criteria

- [ ] Every file under `modules/` appears in the frontmatter `modules:`
  list and is named in the hub body with its load condition
- [ ] `python3 plugins/abstract/scripts/skill_validator.py --path
  <skill-dir>/SKILL.md` reports no module errors, or, where this is
  not a checkout, the reply says the scripted checks were skipped
- [ ] `/sanctum:update-plugins` reports no orphaned or missing modules
  for the skill
- [ ] `estimated_tokens` is a positive integer for the hub alone, not
  the hub plus its modules
- [ ] `python3 scripts/check_skill_graph_drift.py` passes after any
  change to `dependencies:` or `modules:`
