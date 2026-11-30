---
name: doc-generator
description: Generates or remediates documentation with human-quality writing. Use when creating new docs, rewriting AI-generated content, or applying style profiles.
globs: "**/*.md"
alwaysApply: false
category: artifact-generation
tags:
- documentation
- writing
- generation
- remediation
- polish
tools: []
complexity: medium
estimated_tokens: 1600
progressive_loading: true
modules:
- modules/generation-guidelines.md
- modules/remediation-workflow.md
- modules/quality-gates.md
dependencies:
- scribe:slop-detector
---
# Documentation Generator

**A document costs the sum of its readers' time. Earn that
cost or cut.**

Generate documents that are grounded in specific claims, lead
with their thesis, and earn every sentence. Filler phrases like
"In today's fast-paced world" and vague descriptors like
"thorough" or "complete" without evidence are bloat. So is
any sentence that does not carry, instance, bound, or repeat
the document's one takeaway.

This skill enforces both **sentence-level cleanliness** (no
slop vocabulary, em dash overuse, or sycophantic openers) and
**document-level economy** (thesis-first, every sentence
earns weight, repetition reserved for the thesis). See
`Skill(scribe:slop-detector)` module `document-economy.md`
for the full rubric.

## When NOT To Use

- Converting an external file into markdown (use
  `leyline:document-conversion` and its `project-import` module)
- Scanning existing prose for AI patterns (use `scribe:slop-detector`)

## Core Writing Principles

Use active voice and an authorial perspective. Explain the
reasoning behind technical choices (why this database, not
that one) rather than presenting neutral boilerplate. Use
bullets sparingly for short, parallel summaries. Convert
multi-line bullet waterfalls into prose so the reasoning
survives.

### Vocabulary and Style

Write the plain word a practitioner would say aloud, and vary
sentence shape so no two in a row share a skeleton. Use the
imperative mood for docstrings ("Validate input"). Give code a
mechanism rather than a mind: "the parser accepts nested
blocks". These are stated as what to do, with the reason in
reach, because a list of banned forms in the drafting prompt
costs content: banning one word at generation cut response
comprehensiveness 14-48% across seven models (arXiv
2604.13006). The detector in Step 4 carries the bans.

| Instead of | Use |
|------------|-----|
| fallback | default, secondary |
| leverage | use |
| utilize | use |
| facilitate | help, enable |
| comprehensive | thorough, complete |

### 9. Limit Humanizing Constructs

"Lives under," "speaks to," and similar phrases only make sense
for living things.

### 10. Imperative Mood for Docstrings

"Validate" not "Validates" (per PEP 257, pydocstyle, ruff).

### 11. One Term per Concept, One Home per Fact

When a concept already has a name, use the term the repository
already uses. A new synonym makes readers ask whether two things
exist. When a number, threshold or path is stated in another file,
link to the file that states it. A second copy drifts, and code left
inconsistent with its docs is measurably more bug-prone
(`docs/knowledge-corpus/decoherence.md`).

When a document replaces another, describe only the current state in
the new one. The superseded document gets the forward pointer and its
status: deleted, deprecated, or still valid for a named case. The
commit message records the supersession.

## Required Progress Items

1. `doc-generator:scope-defined` - Target files and type identified
2. `doc-generator:style-loaded` - Style profile applied (if available)
3. `doc-generator:content-drafted` - Initial content created
4. `doc-generator:slop-scanned` - AI markers checked
5. `doc-generator:quality-verified` - Principles checklist passed
6. `doc-generator:user-approved` - Final approval received

## Mode: Generation

For new documentation:

### Step 1: Define Scope

```markdown
## Generation Request

**Type**: [README/Guide/API docs/Tutorial]
**Audience tier**: [newcomer | practitioner | expert | persona: <one line>]
**Audience**: [developers/users/admins]
**Audience size**: [1 / small team / org / public]
**Read frequency**: [once / weekly / per-invocation]
**Thesis**: [one sentence the reader must walk away with]
**Length target**: [~X words or sections]
**Style profile**: [profile name or "default"]
```

Give the **Length target** as a number of words. Current
Claude models default to longer responses, and Anthropic's
prompting guide for Opus 5 says to prompt for length explicitly,
since lowering effort does not reliably shorten what it writes.
A number also lets the result be checked.

The **Thesis** field is required. If you cannot state the
takeaway in one sentence, the scope is not ready. Audience
size and read frequency feed the reader-time budget (see
`scribe:slop-detector` module `document-economy.md`): a
skill loaded daily by 50 users has a wildly different
budget than a 1:1 design note.

**Audience tier** is required too, and when the request
omits it, **ask, do not guess**. A guessed reader produces
a document that reads as competent and serves nobody. The
tier table, the Socratic set for eliciting one, and the
creative-writing carve-out are in `scribe:slop-detector`
module `audience-targeting.md`.

The tier decides what survives the draft:

| Tier | Keep | Move to a deep dive |
|------|------|---------------------|
| `newcomer` | The one path that works, end to end | Internals, history, alternatives considered |
| `practitioner` | Repo-specific facts they cannot derive | General-domain teaching |
| `expert` | The novel claim and its numbers | Nothing. Deep dives land here |

### Step 2: Load Style (if available)

If a style profile exists:
```bash
cat .scribe/style-profile.yaml
```

Apply voice, vocabulary, and structural guidelines.

### Step 3: Draft Content

**Lead with the thesis.** The first paragraph must state the
single takeaway. If a reader stops after the lead, they should
still leave with the message. This orders the finished text, not
the thinking: work the content out first, then put its
conclusion in the lead. A model told to state an answer before
it reasons loses accuracy, up to a 67% relative drop (arXiv
2601.22035), and answer-first output schemas cause steep drops
where reasoning-first ones match free-form (Structure Tax, AACL
2026). Echo the thesis once in the body
and once at the close. Cut every other repetition.

Follow the 10 core principles above. For each section:

1. Start with the essential information (state the thesis or
   a clear instance of it)
2. Add context only if it adds value (does it carry, instance,
   or bound the thesis?)
3. Use specific examples (one is proof; two is emphasis;
   three is filler)
4. Prefer prose over bullets
5. End when information is complete (no summary padding,
   no "in conclusion" restatements)

**Run the cut test on every section** against the declared
tier: keep what the reader needs before they can act, link
what they need later, extract what only a higher tier wants,
delete what no tier wants. Extraction is the verdict that
gets skipped. Content a `newcomer` cannot use is usually not
weak, it is answering a question they have not asked yet.
Move it to `modules/<topic>.md` for a skill or
`docs/<topic>.md` for a repo doc, and link it from
the parent's lead. Never delete to hit a tier.

### Step 4: Run Slop Detector

```bash
uv run --with pyyaml python scripts/slop_score.py --audit <files>
```

```
Skill(scribe:slop-detector)
```

The script locates every finding with a file and a line,
including the low-confidence and opt-in categories the merge
gate does not score. The skill says how to rewrite each one.
Fix the findings before proceeding, and leave `(low)` and
`(medium)` hits for a person to judge.

The fix is a second pass over the draft, scoped to what fired:
rewrite each flagged span and leave every other sentence as
drafted. Numbers, code, commands, links and named sources come
through the rewrite unchanged, and a fix that would change one
is a question for the author. Two-pass generation recovered
59-96% of the length a constrained single pass lost (arXiv
2604.13006).

Copy the draft before the fix pass, then check that the fixes
dropped none of those facts:

```bash
cp draft.md draft.pre.md        # before the fix pass
cd plugins/scribe && PYTHONPATH=src uv run python -m scribe.preservation \
  ../../draft.pre.md ../../draft.md
```

It exits 1 and names each lost fact. A deletion the fix meant,
such as a hallucinated path, is passed with `--allow`.

### Step 5: Quality Gate

Verify against checklist:

Sentence-level:
- [ ] No tier-1 slop words
- [ ] Em dash count < 3 per 1000 words
- [ ] Bullet ratio < 40%
- [ ] All claims grounded with specifics
- [ ] No formulaic openers or closers
- [ ] Authorial perspective present
- [ ] No emojis (unless explicitly requested)

Document-level (document-economy module):
- [ ] Thesis stated in the lead, single and clear (2/2)
- [ ] >80% of sentences carry, instance, bound, or repeat
      the thesis (2/2)
- [ ] Thesis echoed at least 3 times; non-thesis repetition
      cut (2/2)
- [ ] Writing time roughly proportional to (audience size ×
      read frequency × per-read time)

Audience (audience-targeting module):
- [ ] A tier is declared, and was asked for rather than
      guessed when the request omitted it (2/2)
- [ ] Every section serves the declared tier
- [ ] Off-tier content was extracted and linked, not deleted
- [ ] Each new deep dive declares its own tier

## Mode: Remediation

For cleaning up existing content:

Load: `@modules/remediation-workflow.md`

### Step 1: Analyze Current State

```bash
# Get slop score
Skill(scribe:slop-detector) --target file.md
```

### Step 2: Section-by-Section Approach

For large files (>200 lines), edit incrementally:

```markdown
## Section: [Name] (Lines X-Y)

**Current slop score**: X.X
**Issues found**: [list]

**Proposed changes**:
1. [Change 1]
2. [Change 2]

**Before**:
> [current text]

**After**:
> [proposed text]

Proceed? [Y/n/edit]
```

### Step 3: Preserve Intent

Never change WHAT is said, only HOW. If meaning is unclear, ask.

### Step 4: Re-verify

After edits, re-run slop-detector to confirm improvement.

## Docstring-Specific Rules

When editing code comments:

1. **ONLY modify docstring/comment text**
2. **Never change surrounding code**
3. **Use imperative mood** ("Validate input" not "Validates input")
4. **Brief is better** - remove filler
5. **Keep Args/Returns structure** if present

## Module Reference

- See `modules/generation-guidelines.md` for content creation patterns
- See `modules/quality-gates.md` for validation criteria

## Integration with Other Skills

| Skill | When to Use |
|-------|-------------|
| slop-detector | After drafting, before approval |
| style-learner | Before generation to load profile |
| sanctum:doc-updates | For broader doc maintenance |

## Exit Criteria

- [ ] Content created or remediated
- [ ] Slop score < 1.5 (clean rating)
- [ ] Audience tier declared in the request and honored in the draft
- [ ] Document economy score >= 7/8, audience fit scoring 2/2
- [ ] Every extraction landed in `modules/` or `docs/`
  and is linked from the parent's lead
- [ ] Quality gate checklist passed
- [ ] User approval received
- [ ] No emojis present (unless specified)
