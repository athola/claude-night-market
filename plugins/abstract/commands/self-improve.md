---
name: self-improve
description: Improve the harness from the previous session, grading earlier fixes first.
usage: /self-improve [--current] [--dream N] [--no-workflow] [--propose-only]
---

# Self-Improve

Reflect on the previous coding session and improve the harness from what
it shows: inefficiencies, failures, successes, tradeoffs and design
decisions. Each change is tested, committed, and graded by a later run.

Load `Skill(abstract:self-improve-playbook)` for the constraints. This file only
maps the arguments.

## Arguments

| Argument | Effect |
|----------|--------|
| (none) | Mine the previous session in this project |
| `--current` | Mine the running session, for one that continued after a compaction |
| `--dream N` | Consolidate the last N sessions and act only on recurring signals |
| `--no-workflow` | Run the four lenses in this session, without the `abstract:self-improve-reflect` workflow |
| `--propose-only` | Stop after ranking proposals; apply nothing |

## Steps

1. Mine, storing the digest:
   `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/self_improve.py mine --store --out <scratch>/digest.json`.
   With `--dream N`, run `dream --sessions N` as well.
2. Grade earlier changes with `self_improve.py ledger assess`. Every
   `recurred` entry becomes the first proposal.
3. Reflect. Run the `abstract:self-improve-reflect` workflow with
   `{digest, repo, ledger, aggregate}`, or apply the four lenses in the
   session with `--no-workflow` or when workflows are off.
4. Show the ranked proposals with their refuted and unverified findings.
   Stop here with `--propose-only`.
5. Apply proposals in priority order. Write the failing test first, make
   the delta, run the suite, and commit through the hooks.
6. Record each applied change with `self_improve.py ledger record`, and
   draft journal entries for the decision-journal confirm step.

## Output

A short report covering:

- the session reviewed
- the ledger verdicts
- applied changes, each with its commit and prediction
- proposals left for later
- refuted findings, each with the reason it was refuted
