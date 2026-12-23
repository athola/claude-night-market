---
name: self-improve
description: 'Improve this repo harness from the previous session. Use after a session ends here. For other repos use abstract:self-improve.'
---

# Self-Improve, Night Market Flow

`Skill(abstract:self-improve-playbook)` does the work: it mines the transcript,
grades earlier changes, reflects, and applies small tested deltas. This
file adds what is particular to this repository, where the harness under
improvement is also the product.

Run it as `/self-improve`, with the same arguments as
`/abstract:self-improve`. The miner is
`plugins/abstract/scripts/self_improve.py`.

## Before proposing anything

- **Check the settled battles.** `Skill(night-market-failure-archaeology)`
  lists approaches that were tried and reverted. Cross-plugin DRY is one:
  it was tried and reverted (ADR-0001). A proposal that repeats one is
  refuted unless it names what changed since.
- **Search the collective memory.** `Skill(night-market-collective-memory)`
  covers Discussions, the journal and the ADRs. A lesson already recorded
  gets its status advanced.

## Where a change lands

| Change | Home here | Gate it must pass |
|--------|-----------|-------------------|
| Hook | The plugin that owns the behavior, `plugins/<p>/hooks/` | `Skill(abstract:hook-authoring)`; Python 3.9 syntax (`tests/test_python39_compat_workflow.py`) |
| Rule | `.claude/rules/` | `bounded-autonomy.md`: an invariant cites the incident behind it, which the digest's evidence line supplies |
| Skill delta | The skill's own file | `skill-exit-criteria.md`; `scripts/slop_score.py --audit` on the changed markdown |
| Workflow | `plugins/<p>/workflows/` | `tests/test_shipped_workflows.py`, including a dead-agent case |
| Lesson or tradeoff | `docs/lessons-learned.md`, `docs/tradeoffs.md` | `plugins/leyline/scripts/journal_append.py`, draft shown first |
| Design decision with lasting reach | `docs/adr/` | Numbered after the highest existing ADR |
| Anything user-visible | `CHANGELOG.md` under Unreleased | Plain-language entry |

Plugins are self-contained deployables. A fix lands in the plugin whose
behavior it changes. Do not import across plugins to share it.

## What a run in this repository should produce

- A digest of the session reviewed, stored under `~/.claude/self-improve/`
- Ledger verdicts for every earlier entry
- Each applied change as its own commit, passing the pre-commit hooks,
  with a ledger entry naming the commit
- Lesson drafts for the failures it found, shown before they are appended

Merging stays with a person. Trust delivery keeps pull requests as the
human gate (ADR-0029), and an improvement chosen by the harness itself is
the case that ADR was written for.

## Exit Criteria

- [ ] `night-market-failure-archaeology` was consulted, and no applied
      change repeats a reverted approach
- [ ] Every applied change passed the gate in its row above, and the
      commit exists
- [ ] `python3 plugins/abstract/scripts/self_improve.py ledger assess` ran,
      and its output is in the report
- [ ] Journal entries exist only for drafts a person confirmed
