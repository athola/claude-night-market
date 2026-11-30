---
paths:
  - "**/*.md"
---

# Slop: sentence-level checks and fixes

Loaded when markdown is in play. The core rule,
`.claude/rules/slop-scan-for-docs.md`, carries the command that finds
each of these with a file and a line.

The list below says what each finding means and how to rewrite
it. Reach for a hand-written grep only when the script is
unavailable.

1. Verify prose lines wrap at 80 chars (see
   `.claude/rules/markdown-formatting.md`)
2. Em dashes: target 0-2 per 1000 words, zero in new prose.
2a. Double-dash em-dash substitution: any prose ` -- ` (outside
   code blocks and `| -- |` table cells) is slop. Replace with
   a colon or rewrite the sentence. `--` is a shell
   end-of-options separator and is not punctuation.
2b. Prose semicolon splices. A semicolon joining two
   independent clauses reads more naturally as two sentences or
   joined by "and" or "but". Rephrase rather than swapping in an
   em dash, which is usually what the semicolon replaced, or a
   ", so" tail (2c).
   Since 2026-09-18 the unambiguous splice (no comma on either
   side, lowercase continuation) is scored at high confidence.
   A list whose items carry internal commas is the one durable
   keep, and the pattern does not match it.
2c. Consequence tails. "The index was stale, so the lookup
   missed" appends a consequence with a comma and "so". One is
   ordinary English. A page that explains every fact this way
   reads as generated. First ask whether the reader needs the
   consequence at all, and delete it when they do not. Otherwise
   give it its own sentence, lead with the cause, or name the
   mechanism. `tier5.so_connective` marks each tail at medium
   confidence, and `--audit` reports a density above 2.0 per
   1000 words.
3. Scan for tier 1 slop: "structured", "comprehensive",
   "actionable", "seamless", "robust", "myriad",
   "empower", "navigate" (as metaphor)
4. Scan for self-narration of structure: "Let's dive
   into", "In this section, we will...", "We'll cover...",
   "By the end of this guide..."
5. Scan for hedging seesaw: "While X has its merits..."
6. Scan for parallel "not just" / "not only X, but also Y"
7. Check for participial tail-loading: sentences ending
   with ", [verb]-ing ..."
8. Normalize British spellings to American (default).
   Use `scribe.spelling.to_american`, which preserves case and
   skips code, inline code, and URLs. Use an explicit word
   list, never a `-ise`/`-our` suffix rule (surprise,
   exercise, analysis are correct as-is).
   Opt out per project via `.slop-config.yaml`
   (`spelling: british`) or per word via the allowlist;
   leave proper nouns ("Labour Party") and quoted text
   alone. Detail: `Skill(scribe:slop-detector)` module
   `spelling-normalization.md`.
9. Run full `Skill(scribe:slop-detector)` if file > 100
   words

## Fix before committing

- Rewrite the sentence an em dash sits in, ending it or
  joining with a comma. A parenthesis or a double hyphen in its
  place is the same tell in a new form: one practitioner's
  em dash ban produced parentheses in every paragraph, and the
  unslop skill bans both substitutes (rule 13). In prevention
  mode (docs you just generated), the target is zero em-dashes
- Replace "structured" with nothing (usually filler) or a
  specific word
- Replace "actionable" with "specific" or "concrete"
- Replace "comprehensive" with "thorough" or "complete"
- Replace "navigate the X" (metaphor) with "use" or
  "follow" or delete
- Replace "empower users" with "let users" + verb
- Replace "myriad" with "many" + a count if you have one
- Break up participial phrases into separate sentences
- Replace ASCII arrows (`->`, `→`) used as prose
  connectors with "to", "into", or "produces" (arrows
  are fine in code and type signatures)
- Replace `+` used as a prose conjunction with "and" or
  rewrite the sentence (fine in code, math, version strings,
  and diagram labels)
- Replace a prose semicolon splice with a period (two
  sentences) or "and" / "but". Keep the semicolon only when
  removing it creates ambiguity, such as a list whose items
  carry internal commas
- Question every ", so" tail before rewording it. Delete a
  consequence the reader can infer. Give a needed one its own
  sentence, lead with the cause ("Because the index was stale,
  the lookup missed"), or name the mechanism that links the two
- Strip "Let's", "We'll", "In this guide" framings. Start
  the sentence at the substantive content
- Replace hedging seesaw with a position
- Replace "not only X, but also Y" with the simpler form
- Replace British spellings with American by default
  (colour to color, organise to organize, centre to
  center, licence to license, catalogue to catalog). In
  prevention mode the target is zero British spellings.
  Keep British only when the document opts out or the term
  is a proper noun or direct quote

## Anti-goals (do not over-correct)

Aggressive de-slopping has its own failure modes. Before
applying a fix, verify it does not violate the anti-goals
in `Skill(scribe:slop-detector)` module `anti-goals.md`:

- Do not strip safety comments on `unsafe` blocks or
  contract-bearing code
- Do not collapse public API error variants
- Do not "simplify" typed errors to boxed/dynamic errors
- Do not inline a function with a domain-specific name
  just because it is short
- Do not touch generated code, vendored code, or
  historical changelog entries
- Do not auto-apply `confidence: low` findings; surface
  them for human decision
