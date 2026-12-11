---
maturity: growing
type: tradeoffs
updated: 2026-08-23
---

# Tradeoffs

Decisions made over this project's lifetime, and the alternatives
we deliberately gave up. Records the *why*, not just the *what*.

## Active index

| ID | Status | Title | Date |
|----|--------|-------|------|
| TR-001 | accepted | Test-quality vagueness is about the expectation, not the variable name | 2026-08-23 |
| TR-002 | accepted | Retiring the coercion apparatus in favor of a strength budget | 2026-08-25 |
| TR-003 | accepted | Pinning mypy below 2 for as long as a plugin targets Python 3.9 | 2026-09-09 |
| TR-004 | accepted | Measure skill activation with the native eval runner and an offline confusability guard | 2026-10-30 |
| TR-005 | accepted | Measure activation from kept traces in a copied run host | 2026-11-03 |
| TR-006 | accepted | Keep exact search and FTS5 instead of pg_vectorsearch or an ANN index | 2026-12-04 |
| TR-007 | proposed | Guard suggestions: remove a guess before adding a branch | 2026-12-11 |

## Decisions

## TR-001: Test-quality vagueness is about the expectation, not the variable name

- Status: accepted
- Date: 2026-08-23
- Phase: review
- Deciders: repository owner (ratified 2026-08-23), Claude session
- Links: 617a218b, plugins/sanctum/scripts/quality_checker.py, plugins/sanctum/tests/test_quality_checker.py
<!-- key: bf5ae88ad355 -->

### Context & problem

quality_checker.py scored a 37-test file at 0/100 while every test passed and
every branch it guarded was covered. Two of the four causes were rules that
punished shapes which were not defects: an assertion was called vague whenever
the compared variable was named `result`, and deductions, counted per issue with
no cap, let file length decide the score. Both rules had existing tests pinning
them. Revising them meant changing assertions that a reader could mistake for
deliberate invariants.

### Decision drivers

- A score has to discriminate. 0/100 for a good long file and 0/100 for an empty one carry the same information, which is none.
- An invariant test must not be weakened silently.
- The provenance matters: SAN-008 through SAN-010 were an extraction epic that moved this predicate out of inline code. The `result ==` rule was inherited by that move, not argued for.

### Options considered

| Option | Pros | Cons / what it sacrifices |
|--------|------|---------------------------|
| Existence-only vagueness plus proportional budgets (chosen) | Flags assertions that state no expectation (bare name, comparison against None); charges each category by the share of tests it touches | Loses the naming smell the old rule caught by accident: `assert result == 5` no longer prompts a better variable name |
| Keep the name-based rule, cap the deductions only | Smaller change; the four false positives on any file using `result` stay, but capped | Still charges points for specific, correct assertions, and the category cap hides that rather than fixing it |
| Drop the assertion-quality category entirely | No false positives at all | Loses the genuine catch: a test whose only assertion is `assert result` proves nothing about the value |

### Decision

Option A. `_is_vague_result_assertion` now returns True for a bare name and for any comparison against None, and False for a comparison against a concrete value whatever the variable is called. Static categories carry budgets, and naming, assertion and BDD deductions scale with the share of tests affected.

The sequence was modify, then flag, then ratify: the three pinned tests were updated in 617a218b, surfaced for review with the preserve, layer and revise options stated, and the revision was ratified rather than reverted. Recording the order honestly matters more than implying the flag came first.

### Y-statement

In the context of scoring test quality, facing a rubric that returned 0/100 for a suite with 37 passing tests, we chose an existence-only vagueness rule and proportional category budgets over the inherited name-based heuristic and uncapped per-issue counting, to make the score discriminate between a long good file and a bad one, accepting that a generically named variable is no longer flagged by the assertion check.

### Consequences

- Positive: The same file scores 88 where it scored 0, a file with no assertions and no docstrings scores 28, and every result carries a score_breakdown naming the deduction per category
- Negative / debt accepted: Reversal is one predicate
  (`_is_vague_result_assertion`) plus its three tests, a cheap undo if the
  naming smell turns out to be worth the false positives. Revisit if reviewers
  start seeing `result` variables spread through new test files

## TR-002: Retiring the coercion apparatus in favor of a strength budget

- Status: accepted
- Date: 2026-08-25
- Phase: review
- Deciders: repository owner (PR #662 review), Claude session
- Links: ed8726dd, .claude/rules/bounded-autonomy.md,
  plugins/abstract/skills/skill-authoring/modules/persuasion-principles.md

### Context & problem

Four assets existed to make the model comply: the `abstract:bulletproof-skill`
command, whose stated purpose was hardening skills "against rationalization and
bypass behaviors", and three shared modules carrying a tiered intensity ladder,
a ceremonial declaration ("Iron Law Checkpoint: I am about to create
[filename]") and a rationalization table. Their shared premise came from a study
measuring persuasive phrasing: 33% instruction compliance plain, 72%
persuasion-enhanced.

That study measured compliance, and compliance is not correctness. Doubling the
rate at which a model follows an instruction helps only where the instruction
fits the situation, and doubles the damage where it does not, most reliably in
exactly the situations the author never saw.

### Decision drivers

- Because each of the four had at least one reference, none met the strict
  auto-delete bar. The case had to be made on subject matter.
- A large cull could not be justified on duplication. Measured against the
  GitSkills baseline (3,797,117 public `SKILL.md` files, 50.5% byte-identical
  copies), this repository's 759 skill files have 759 distinct contents and zero
  byte-identical copies. Whatever is wrong with 209 skills, it is not that they
  are each other.
- Overlap with `superpowers` is also small. On bodies with frontmatter and code
  blocks stripped, no pair exceeds 0.22 Jaccard similarity; the highest is 0.17.
  The repository already defers to superpowers in 14 skills and 172 references.

### Options considered

| Option | Pros | Cons / what it sacrifices |
|--------|------|---------------------------|
| Retire the four, state a strength budget (chosen) | Each statement is classified invariant, default, or map, and most content is a map. An invariant needs a named failure this repository actually hit | Loses a per-skill hardening pass that produced visible ceremony, so "we hardened it" is no longer a thing anyone can report |
| Keep them, soften the phrasing | No reference repair, no lost capability | The premise stays. Softer coercion is still coercion tuned to defeat a session's judgment |
| Delete and replace nothing | Smallest surface | Leaves authors with no answer to "how hard should this push", which is the question the retired modules were answering badly |

### Decision

Option A.
`plugins/abstract/skills/skill-authoring/modules/persuasion-principles.md` is
the viable alternative and it ships with the plugin: it carries the three-row
budget, what earns an invariant, the intent-constraints-exit-criteria shape, and
the anti-patterns each retired asset embodied.
`shared-modules/skill-selection-judgment.md` records why the older advice was
retired. Repository-wide, `.claude/rules/bounded-autonomy.md` states the same
for local work.

References were repaired mechanically: 7 for the command, 7, 4 and 21 for the
modules.

### Y-statement

In the context of skill authoring, facing four assets built to maximize model
compliance, we chose a strength budget that classifies each statement as
invariant, default or map over a per-skill hardening pass and an intensity
ladder, to keep instructions accurate in situations their author did not
anticipate, accepting that a skill can no longer be declared "bulletproofed" as
a discrete step.

### Consequences

- Positive: An author now has a test for how hard to push, and an invariant
  carries a burden of proof (a linked issue or journal entry, not "a model might
  get this wrong")
- Negative / debt accepted: Three deletions were recommended by the same triage
  and not executed, each for a stated reason rather than an oversight.
  `conserve:action-first-output` is 297 lines for an output-formatting
  preference with one caller. `abstract:friction-detector` is 220 lines with one
  caller. `sanctum:tutorial-updates` is 626 lines, and its "one caller" came
  from the qualified count, which undercounts. Revisit these when the reference
  measurement is trustworthy; the failure modes of both counting methods are
  recorded in
  `plugins/abstract/skills/skill-graph-audit/modules/interpretation.md`

## TR-003: Pinning mypy below 2 for as long as a plugin targets Python 3.9

- Status: accepted
- Date: 2026-09-09
- Phase: review
- Deciders: night-market maintainers
- Links: tests/test_mypy_ceiling_holds_for_3_9_targets.py
<!-- key: 0d9dba3de2d8 -->

### Context & problem

Twenty-three pyproject files pin `mypy>=X,<2` on 28 lines, and no comment,
changelog entry or document said why. A dependency scan read the ceiling as
the one blocking upper bound in the repository, since mypy 2.3.1 is
current, and proposed widening it.

### Decision drivers

- The hooks run on the system interpreter, which is 3.9.6 on macOS, and 22
  of 23 plugin configs set `python_version = "3.9"`.
- mypy 2.x refuses that setting. It does not fail: it prints a note and
  checks the file against 3.10+ semantics instead.
- A gate that reports success while checking the wrong target is worse than
  no gate, because nothing downstream can tell.

### Options considered

| Option | Pros | Cons / what it sacrifices |
|--------|------|---------------------------|
| Keep `<2` and write down why (chosen) | The 3.9 target keeps being enforced. The rationale becomes a test rather than 28 comments that drift. | The repository stays on mypy 1.x and does not get 2.x checks or speed. The next scan will flag the ceiling again unless it reads the test. |
| Widen to allow mypy 2.x | Current major, new checks, faster. | Silently stops catching 3.10-only syntax in code the 3.9 hooks run. Measured: mypy 2.3.1 reports `Success` on `def f(x: int \| None)` under a 3.9 config that mypy 1.20.2 rejects. |
| Drop the 3.9 target, then widen | Removes the constraint at its source and unblocks mypy 2.x. | Requires every hook to run on 3.10+, which the system interpreter is not. That is a much larger change than a dependency bump. |

### Decision

Keep `mypy>=X,<2` wherever `python_version = "3.9"` is set, and enforce the
pairing with a contract test over every pyproject. The ceiling is retired by
dropping the 3.9 target, not before.

### Y-statement

In the context of type-checking hooks that run on the system Python 3.9.6,
facing a dependency scan that reads `mypy<2` as stale, we chose to keep the
ceiling and pin it to the 3.9 target with a test, over adopting mypy 2.x, to
keep the checker enforcing the interpreter the code actually runs on,
accepting that this repository stays on mypy 1.x until the 3.9 target goes.

### Consequences

- Positive: the pairing is now falsifiable. Removing `<2` from any
  pyproject that targets 3.9 turns that case red, and the assertion
  message says what breaks.
- Negative / debt accepted: mypy 1.x reaches end of life eventually,
  and this repository needs the 3.9 target gone before then. Revisit
  when the hooks stop running on the system interpreter, or when mypy
  1.x stops receiving fixes, whichever comes first.

## TR-004: Measure skill activation with the native eval runner and an offline confusability guard

- Status: accepted
- Date: 2026-10-30
- Phase: brainstorm
- Deciders: maintainer, claude
- Links: docs/plans/2026-10-30-war-room-activation-quality.md,
  .attune/activation-quality-brief.md
<!-- key: f5379a35b49e -->

### Context & problem

No way to say 'this library activates the right skill X% of the time, and change
Y moved that number'. The removed forced-eval harness (7566cb323) measured 100%
on a small set with no negatives, on the ceiling. Probes on 2026-10-30 showed
`claude plugin eval` can load every plugin in one case from the repo root and
that kept traces name the skill called, at about $0.20 per full-library run.

### Decision drivers

Defensible before/after claims; library-wide competition between skills; token
cost; harness fidelity; no prompt logging.

### Options considered

| Option | Pros | Cons / what it sacrifices |
|--------|------|---------------------------|
| A1 native claude plugin eval suite at repo root (chosen) | Real activation, harness-owned runner, repeated runs and cost ceilings built in | $0.20 per run; per-run tool calls only via kept traces |
| A2 custom claude -p stream-json runner | Full control | Re-implements the native runner and drifts from the harness users run |
| A3 offline BM25 confusability router (chosen) | Free, per-commit, picks near-miss prompts | A proxy; cannot claim activation |
| A4 production telemetry hook | Real usage, free | Logs user prompts in every session; unlabeled |

### Decision

Build A1 as the measurement of record and A3 as the free per-commit guard. Defer
A4 to its own opt-in decision. Reject A2.

### Y-statement

In the context of routing night-market's skills, commands and workflows by
description, facing no defensible activation number, we decided for a
native-eval suite with an offline confusability router and against a custom
runner and session telemetry, to achieve paired, fingerprinted before/after
claims at a tiered cost, accepting that live numbers cost money and the router
is only a proxy.

### Consequences

- Positive: A number with intervals and an exact paired test; a free per-commit
  confusability gate; near-miss prompts chosen from data.
- Negative / debt accepted: Live runs cost $5-60 per tier; labels written by
  maintainers can echo description wording; production misroutes stay unmeasured
  until A4.

## TR-005: Measure activation from kept traces in a copied run host

- Status: accepted
- Date: 2026-11-03
- Phase: execute
- Deciders: maintainer, claude
- Links: scripts/activation/host.py,
  docs/adr/0004-skill-description-budget-optimization.md,
  commit 8521a4ed3
<!-- key: f2a90b7c1b68 -->

### Context & problem

`claude plugin eval` loads case `plugins:` only from under its containment root,
and its graders report pass or fail without saying which skill fired. The metric
needs every plugin loaded, mutated descriptions for the self-check, and the
exact skill called.

### Decision drivers

Containment (L5); an exact confusion matrix; mutation without touching the repo;
disk and time per run.

### Options considered

| Option | Pros | Cons / what it sacrifices |
|--------|------|---------------------------|
| Copied run host per run, skipping tests, data and dot-directories other than .claude-plugin, metrics from kept traces (chosen) | Containment holds; mutations stay out of the repo; the trace names the skill fired; about 48 MB and 6 s per host | Depends on --keep-temp keeping traces; a host build step per run |
| Hard-linked run host | Near-zero disk | The runner refuses a plugin file with more than one name: every case errored in the 2026-11-03 smoke run on 2.1.317 |
| Run at the repo root, metrics from grader verdicts | No host step; graders are documented | Mutation would edit the working tree; graders cannot say which wrong skill fired |

### Decision

Copy plugins into a host under evals/activation/.runs/<run-id>/ for every run,
and compute every metric from the kept traces. Grader verdicts are a convenience
view only.

### Y-statement

In the context of measuring activation with `claude plugin eval`, facing its
containment rule, its refusal of hard links and graders that only report pass or
fail, we decided for a copied run host per run and trace-derived metrics, and
against hard links or running at the repo root, to achieve whole-library runs,
safe mutation and an exact confusion matrix, accepting about 48 MB of disk per
kept host and a dependency on --keep-temp.

### Consequences

- Positive: Mutation never touches the repo; confusion is exact.
- Negative / debt accepted: If --keep-temp stops keeping traces, the analyzer
  has no input. A plugin that grows a large tracked directory grows every host;
  revisit if a host passes 100 MB.

## TR-006: Keep exact search and FTS5 instead of pg_vectorsearch or an ANN index

- Status: accepted
- Date: 2026-12-04
- Phase: review
- Deciders: maintainer, claude
- Links: docs/knowledge-corpus/pg-vectorsearch.md,
  plugins/gauntlet/src/gauntlet/search.py, tome session 6cee37a1
<!-- key: d2af1cfbbc10 -->

### Context & problem

HN 50086165 announced pg_vectorsearch, a Timescale PostgreSQL extension whose
PRISM index (IVF routing plus RaBitQ quantization) beats pgvector HNSW at 1M to
100M vectors in the vendor's benchmarks. The question was whether gauntlet or
another plugin should adopt it or a vector index like it.

### Decision drivers

- Largest local corpus: 30,980 gauntlet graph nodes
- Hooks are stdlib-only on Python 3.9 and no plugin runs a database server
- Exact numpy search over 31k x 384 measured 0.62 ms per query with recall 1.0
- pg_vectorsearch is alpha, PostgreSQL 18+, with vendor-only benchmarks

### Options considered

| Option | Pros | Cons / what it sacrifices |
|--------|------|---------------------------|
| Keep FTS5 and exact search, add no ANN index (chosen) | No server, no new dependency, recall 1.0, sub-millisecond at current scale | Memory grows linearly: about 1.5 GB at a million 384-dimension vectors |
| Adopt pg_vectorsearch | Fast at 1M to 100M vectors, small index | Needs a PostgreSQL 18 server and a C extension. Alpha with on-disk format churn, incomplete filtered search, and a scale we lack |
| Add sqlite-vec now | Embedded, sits beside the SQLite graph | Pre-v1. No embeddings exist to index yet, and whether dense beats BM25 here is unproven |

### Decision

Add no vector index to any plugin. If semantic code search is wanted later,
first measure dense against tuned BM25 on this repository's queries, then use
exact numpy search or sqlite-vec. Revisit an ANN index only past about a million
vectors.

### Y-statement

In the context of choosing retrieval for gauntlet, memory-palace and tome,
facing an announced faster Postgres vector index, we decided for FTS5 and exact
search and against pg_vectorsearch or sqlite-vec, to keep plugins serverless and
recall exact, accepting linear memory growth that becomes a problem near a
million vectors.

### Consequences

- Positive: No server or C extension enters the install path. Retrieval stays
  exact.
- Negative / debt accepted: If gauntlet indexes much larger monorepos, or
  memory-palace gains a large embedded corpus, this decision needs revisiting.
  The trigger is a vector count near one million or a measured dense-retrieval
  win.

## TR-007: Guard suggestions: remove a guess before adding a branch

- Status: proposed
- Date: 2026-12-11
- Phase: review
- Deciders: -
- Links:
  plugins/sanctum/command-modules/fix-pr-modules/addressing-suggestions.md
<!-- key: a8a5ce06753b -->

### Context & problem

Review suggestions on the same code asked both to decline guards for unreachable
internal states and to replace silent defaults with explicit outcomes. Applied
naively the two rules conflict.

### Decision drivers

- Keep diffs minimal
- No hidden implicit choices
- Boundaries take untrusted input even when today's producer is well behaved

### Options considered

| Option | Pros | Cons / what it sacrifices |
|--------|------|---------------------------|
| Decline every guard on a state no current caller produces | Smallest diffs | Keeps silent defaults that guess |
| Apply every suggested guard | No judgment needed | Defensive branches for impossible states |
| Removing a guess wins over adding a branch; values from another process, runtime or library are boundaries (chosen) | Explicit outcomes without dead branches | Needs a call on what counts as a boundary |

### Decision

Replace a defaulting guess with an explicit unknown outcome even for a rare
state; decline a new branch no caller reaches; treat values read from another
process, runtime or library as a boundary.

### Consequences

- Positive: Fixes stay small and explicit; the rule is written where authors
  decide (fix-pr addressing-suggestions.md).
- Negative / debt accepted: A boundary call is still judgment; the reply must
  name the callers or the producer.

## Archive

Superseded or deprecated entries sink here; nothing is deleted (git keeps history).

<!-- ENTRY TEMPLATE: copy a block into the Decisions section above the
Archive heading, assign the next TR-NNN id, and fill it in. The journal_append
helper does this automatically; this block is the fallback for hand-editing.

## TR-NNN: <short decision title>

- Status: proposed
- Date: YYYY-MM-DD
- Phase: brainstorm | specify | plan | execute | review
- Deciders: <names/roles>
- Links: <PR/commit/issue>, <code paths>

### Context & problem

<the situation forcing a choice>

### Decision drivers

- <competing quality / constraint>

### Options considered

| Option | Pros | Cons / what it sacrifices |
|--------|------|---------------------------|
| A (chosen) | ... | ... |
| B | ... | ... |

### Decision

We chose A.

### Y-statement

In the context of <X>, facing <concern>, we chose A over B,
to achieve <quality>, accepting <the sacrifice / road not taken>.

### Consequences

- Positive: <what gets easier>
- Negative / debt accepted: <what gets harder; revisit trigger>
-->
