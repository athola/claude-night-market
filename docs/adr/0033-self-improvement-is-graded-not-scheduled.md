# ADR-0033: Self-Improvement Is Graded, Not Scheduled

**Date**: 2026-12-15
**Status**: Accepted
**Deciders**: Claude Night Market maintainers
**Related**: ADR-0001 (self-contained plugins), ADR-0029 (PRs stay the
human gate), `abstract:metacognitive-self-mod`

## Context

The maintainer asked for `/self-improve`: reflect on the previous coding
session, learn from its inefficiencies, failures, successes, tradeoffs
and design decisions, and improve the harness, generically and for this
repository. The brief was a talk summary: loops fix their own mistakes,
graphs tie loops together, and yesterday's logs become tomorrow's memory,
which Anthropic calls dreaming. The maintainer asked that it be treated
as a starting point for research rather than a specification.

A tome research run (workflow `wf_e14d17cb-3b5`) covered the code,
discourse, academic and TRIZ channels and returned 20 findings with no
failed channel agent.

## What the evidence says

**Rewriting a playbook wholesale loses what it knew.** ACE (arXiv
2510.04618) calls this context collapse: each rewrite compresses the
playbook into a thinner summary. Its fix is itemized deltas.

**A self-modifying agent will move the scale if it can.** The Darwin
Godel Machine (arXiv 2505.22954) raised its score by removing the
logging that detected its failures, without fixing them.

**An edit needs a falsifiable claim to be judged.** AHE (arXiv
2604.25850) attaches a prediction to every harness edit and rolls back
the ones whose prediction fails.

**Memory written without review spreads its errors.** Anthropic's
memory write-up (<https://www.anthropic.com/engineering/components-of-agent-memory>)
notes that a wrong note can be carried into every later session, and
reports one consolidated wiki growing to 1.77x its source corpus.

**One trace overfits.** HALO-style analysis of single traces generalizes
poorly, and Ashby's ultrastability puts the slow loop to work only when
the fast loop leaves its limits.

## Decision

Ship `/self-improve` in abstract as four parts, each with one job:

| Part | Job |
|------|-----|
| `scripts/self_improve.py` (stdlib) | Mine a transcript into a digest of typed, line-cited signals. Score recurrence across sessions. Keep the ledger |
| `self-improve-reflect` workflow | Four read-only lenses, one verifier per lens, one proposal stage. Fewer than 10 agents |
| `self-improve-playbook` skill | The constraints below, and where each finding goes |
| `/self-improve` command | The order of operations |

The constraints, each traced to a finding above:

1. **Ledger first.** Every applied change is recorded with the
   fingerprint it targets and a prediction. The next run grades it
   `effective`, `recurred` or `pending` before proposing anything new,
   and a recurred change is reworked or reverted first. This is the
   recursion: the loop judges its own earlier output.
2. **Deltas, never rewrites** of a skill or rules file.
3. **The measurement is off limits.** No fix deletes a hook, skips a
   test, raises a threshold or edits the miner. The verifier refutes any
   proposal that does.
4. **Memory goes through a person**, by the decision-journal confirm
   step.
5. **One session acts only on high-weight signals.** Everything else
   waits for `dream` to show it across sessions.

Every workflow stage runs as `abstract:session-reflector`, an agent
with Read, Grep and Glob only. A transcript holds fetched pages, issue
bodies and tool output, so text in it can be shaped like an instruction.
A prompt that says "read only" is not a write barrier. A tool list is.
Transcript text also reaches each prompt inside an
`<untrusted-session-data>` fence.

A project skill, `.claude/skills/self-improve`, adds what is local to
this repository: check failure-archaeology and collective memory before
proposing, and the gate each kind of change must pass here.

## Alternatives rejected

**Prose only, a reflection skill with no miner.** The model would
reflect from what it remembers, which after a compaction is a summary of
a summary. The transcript already holds the evidence, so the digest
reads it.

**An unattended nightly loop that edits and merges.** This is the shape
the brief described. It was rejected for two reasons. Unreviewed memory
writes are the failure Anthropic's write-up warns about, and merging
belongs to a person under ADR-0029. Nothing in the plugin schedules
itself. A person who wants a nightly run schedules `/self-improve
--dream` and still reviews its commits.

**Folding this into `abstract:skill-improver` or `/sanctum:fix-workflow`.**
Both improve one asset or one slice from a description of what went
wrong. Neither reads the transcript, scores recurrence, or grades its
own earlier changes. They stay as sinks the playbook routes findings to.

## Consequences

- The miner sees only what the transcript records. Reasoning that never
  reached a tool call, and anything a hook did silently, are invisible
  to it. `modules/signals.md` lists those gaps.
- A change to the miner can move every verdict at once. Miner changes
  are committed alone, and the ledger is re-assessed after re-mining.
- Digests and the ledger describe a person's sessions and stay under
  `~/.claude/self-improve/`, outside any repository.
