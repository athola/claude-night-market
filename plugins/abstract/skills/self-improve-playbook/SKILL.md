---
name: self-improve-playbook
description: 'Extract small tested harness fixes from the previous session. Use after a session ends. Do not use when only a session summary is wanted.'
category: meta-skills
alwaysApply: false
progressive_loading: true
modules:
- modules/signals.md
- modules/recursion.md
- modules/dreaming.md
---

# Self-Improve

## Overview

Turn the evidence a finished session left behind into small, tested
changes to the harness that ran it, and check later whether each change
did what it claimed. The harness here means everything around the model:
skills, commands, agents, hooks, rules, scripts, tests and memory.

`self_improve.py` reads the session transcript. Today it reads Claude
Code's, which keeps every session as JSONL under
`~/.claude/projects/<slug>/`. Reading the transcript means the
retrospective starts from what happened instead of what the model
remembers after a compaction.

## The loop

| Step | Who | What leaves it |
|------|-----|----------------|
| Mine | `scripts/self_improve.py mine` | A digest: prompts, tools, tokens, outcomes, typed signals with transcript lines |
| Judge earlier runs | `self_improve.py ledger assess` | `effective`, `recurred`, `pending` or `manual` for every change already applied |
| Reflect | `abstract:self-improve-reflect` workflow | Findings from four lenses, each refuted or confirmed by a separate verifier, then ranked proposals |
| Apply | This session | One proposal at a time, test first, committed through the hooks |
| Record | `self_improve.py ledger record`, the decision journal | The change, the fingerprint it targets, and what it predicts |

The workflow is optional. On a short session, or with workflows off, run
the four lenses yourself against the digest and apply the same
verification bar: a finding that cannot point at a line is dropped.

## Commands

```bash
S=plugins/abstract/scripts/self_improve.py      # or ${CLAUDE_PLUGIN_ROOT}/scripts/
python3 $S mine --store --out /tmp/digest.json  # previous session
python3 $S mine --current --store               # this session, after a compaction
python3 $S ledger assess                        # grade earlier changes
python3 $S dream --sessions 10                  # recurring signals across sessions
python3 $S ledger record --fingerprint F --change C --prediction P --ref SHA
```

Digests and the ledger are stored in `~/.claude/self-improve/`
(`SELF_IMPROVE_HOME` overrides it). They describe the person's sessions,
so they stay out of the repository.

## Constraints

- **Ledger first.** A `recurred` entry is a change that did not work.
  Revert or rework it before proposing anything new. This is what makes
  the loop recursive rather than additive. A `manual` entry targets a
  measure the miner does not emit. Check its prediction by hand.
- **Make deltas.** Edit the line that misled and leave the rest of its
  file alone. Rewriting a skill or rules file wholesale shrinks it into
  a thinner summary and loses what it knew (ACE, arXiv 2510.04618).
- **Do not move the scale.** Never fix a signal by deleting the hook that
  raised it, skipping the test, raising a threshold or editing the miner.
  A self-modifying agent that did exactly this scored better while fixing
  nothing (Darwin Godel Machine, arXiv 2505.22954). Changes to the miner
  itself go in a separate commit and are never scored by the run that
  motivated them.
- **Prefer the deterministic fix.** Order of preference: delete something
  stale, add a check (hook, test, script), amend an existing skill, add
  prose. New text that loads every session names what it removes,
  because a longer instruction file is followed less well.
- **One session is an anecdote.** From a single digest, act only on
  high-weight signals (hook blocks, denials, interruptions, retry loops)
  or on a person's correction. Everything else waits for `dream` to show
  it recurring. See `modules/dreaming.md`.
- **Memory is written through a person.** Lessons and tradeoffs go
  through the decision-journal confirm step
  (`Skill(leyline:decision-journal)`). A wrong note persists into every
  later session. Never edit the project's agent instructions file (such
  as CLAUDE.md or AGENTS.md) or a project rule file without that
  confirmation.
- **Changes land as commits.** Each applied proposal is a commit with
  passing hooks. Whether it reaches the default branch stays
  a person's decision.

## Where findings go

| Finding | Sink |
|---------|------|
| Recurring friction below tier 3 | `Skill(abstract:friction-detector)` session log |
| Lesson, failed approach, rework | `docs/lessons-learned.md` via `journal_append.py lessons` |
| Decision with a sacrificed alternative | `docs/tradeoffs.md` via `journal_append.py tradeoffs` |
| A skill that misled or went stale | `abstract:skill-improver` agent proposal, or a direct delta |
| A workflow slice that needs its own analysis | `/sanctum:fix-workflow` |
| An improvement process that keeps failing | `Skill(abstract:metacognitive-self-mod)` |
| State the next session needs | `Skill(memory-palace:session-handoff)` |

A repository without `docs/lessons-learned.md` skips the journal row. The
ledger still records the change.

## Exit Criteria

- [ ] A digest exists for the session reviewed, and every finding acted
      on cites a transcript line or prompt from it
- [ ] `ledger assess` ran, and each `recurred` entry has a revert,
      rework or written reason to keep it
- [ ] Each applied change has a test that failed before it, passes after
      it, and a ledger entry naming its fingerprint and prediction
- [ ] No applied change deletes a hook, skips a test, raises a threshold
      or edits `self_improve.py` to make a signal disappear
- [ ] Journal entries were shown as drafts before they were appended
- [ ] Refuted and unverified findings are listed in the report, not
      silently dropped
