**A document costs the sum of its readers' time. Earn that
cost or cut. And: do not ship hallucinations or identity
leaks under any circumstance.**

When creating or updating markdown documentation files
(tutorials, guides, READMEs, book content, SKILL.md files),
you MUST run three layers of checks before reporting
completion: P0 critical patterns, document-level economy,
and sentence-level slop. The first layer fails the doc
outright; the second is structural; the third is local.

## Layer 0: P0 critical patterns (always fail before merge)

Run before anything else. Each of these is categorical:
a single match must be resolved before merge.

1. **Identity leaks**: any "As a large language model",
   "as of my training cutoff", "I cannot provide" must be
   deleted. See `Skill(scribe:slop-detector)` module
   `identity-and-voice-leaks.md`.
2. **Hallucinations**: every backticked identifier, every
   cited file path, every recommended `pip install` /
   `cargo install` / `npm install`, every URL must
   resolve to a real thing. See module
   `hallucination-detection.md`.
3. **Bare stubs in production paths**: every `TODO`,
   `FIXME`, `XXX`, `HACK` must either link to a tracked
   issue or be deleted. See module `stub-and-deferral.md`.

## Layer 1: Document-level economy

Score the document on four checks (0-2 each). Below
7/8 is not ready to ship regardless of how clean the
sentences are.

1. **Thesis-first**: the lead states the single takeaway.
2. **Sentence weight**: every sentence carries, instances,
   bounds, or repeats the thesis. Throat-clears,
   restated headings, and "as mentioned above" are bloat.
3. **Repetition rule**: the thesis is echoed (intro,
   middle, close). Everything else that repeats is cut.
4. **Audience fit**: one reader tier is declared
   (`newcomer`, `practitioner`, `expert`, or a one-line
   `persona`), and every section serves it. When a
   document names no reader, ask for one. Do not infer
   it from the prose.

Check 4 has one move that gets skipped: **extract, do not
delete**. Content that only serves a higher tier goes to
`modules/<topic>.md` for a skill or
`docs/<topic>.md` for a repo doc, linked from
the parent's lead with one line naming who it is for.
Rationale a newcomer cannot use is rarely weak writing.
It is answering a question that reader has not asked yet.

Tier table, the Socratic set for eliciting a tier, and
the creative-writing carve-out (`voice-*`,
`session-to-post`, `fiction-patterns`, where the cut test
does not apply):
`Skill(scribe:slop-detector)` module
`audience-targeting.md`.

Estimate the **reader-time budget** before drafting:
audience size × read frequency × per-read time. Writing
time should match. Cheap to write, expensive to read is
the failure mode worth catching.

Full rubric, table, and worked example:
`Skill(scribe:slop-detector)` module `document-economy.md`.

Audience fit is judgment that no string in the text reveals.
No regex can decide it, and nothing is added to `en.yaml`
for it. The guard is the contract test
`plugins/scribe/tests/test_audience_targeting.py`.

## Layer 2: Sentence-level checks

After Layers 0 and 1 pass, you MUST run
`Skill(scribe:slop-detector)` on each modified file.

**One command locates every finding below:**

```bash
uv run --with pyyaml python scripts/slop_score.py --audit <files>
```

`--audit` reports every category with a file and a line and exits 0.
`--threshold 3.0 docs book/src` gates, `--ratchet REF` fails only a
file that got worse, and `--max-over N` caps how many `plugins/` files
sit over the threshold. Low and medium findings are for a person to
judge. Never auto-rewrite one.

## Where the style rules live

In the detector and a revision step, not in the prompt that drafts.
Draft against a short positive core: the first sentence of the text
answers the question, each sentence carries a fact the reader lacks,
and the words are plain. Then audit, and rewrite only the spans the
audit flags, leaving numbers, code and links as they were.

The evidence is mixed, and this is the reading of it. Banning one word
or opener at generation cut response comprehensiveness 14-48% across
seven models, and a two-pass draft recovered 59-96% of the length
(arXiv 2604.13006). Negative constraints fail more as the banned word
gets likelier (arXiv 2601.08070, one 7B model). Short bans did raise
reasoning accuracy in another study (arXiv 2604.02699), so this rule
keeps the catalog out of the drafting context rather than claiming
every ban backfires. Decision and sources: ADR-0032.

## Modules

| Module | Loads on | Carries |
|--------|----------|---------|
| `slop/sentence-fixes.md` | any markdown | the numbered checks, the fix list, anti-goals |
| `slop/evidence-claims.md` | READMEs, `docs/`, `book/` | layer 3 claim-to-evidence table |
| `slop/scorer-and-gates.md` | the scorer, its config, CI | word floor, notation, the four modes |
| `slop/patterns-negation.md` | the scribe catalog and hooks | tier 5 rationale, negation family |
| `slop/patterns-structure.md` | the scribe catalog and hooks | tier 5 rationale, structural family |

A module loads when the session reads a file its `paths:` match, and
never on a Bash command. A session that audits with the command above
reads `slop/sentence-fixes.md` before fixing what it reports. Read any
other module directly when the work needs it and it has not loaded.
`Skill(scribe:slop-detector)` holds the same guidance for a session
outside this repository.

## Why three layers

Sentence cleanliness is necessary, not sufficient. A
clean-sentence document with an identity leak still ships
AI-generated text that escaped review. A clean-sentence
document referencing a function that does not exist still
documents the wrong world. A clean-sentence document with
no thesis still wastes reader time. Run all three layers.
Fail any, fix and rerun.
