---
paths:
  - "plugins/scribe/**"
  - "scripts/slop_score.py"
  - ".slop-config.yaml"
  - "plugins/hookify/**"
  - "plugins/imbue/hooks/**"
---

# Slop: tier 5 pattern rationale, part 1

These crystallized in early 2026 from Wikipedia *Signs of AI
writing*, Algorithmic Bridge *10 Signs*, Ignorance.ai *Field
Guide to AI Slop*, the Stop-Slop Claude skill, George Kao,
ContentBeta, and OliviaCal. Apply at the same priority as the
numbered checks in `sentence-fixes.md`.

**These are not repo-local rules.** Every category below is
implemented as a `tier5.*` section in
`plugins/scribe/data/languages/en.yaml`, which is the pattern
source `Skill(scribe:slop-detector)` loads at runtime.
Remediation is portable rather than tied to this repository: a
document scanned in any other codebase gets the same findings.
The list below is the human-readable rationale and the rewrite
guidance. The YAML is the enforcement. When adding a pattern
here, add it there too, with a test in
`plugins/scribe/tests/test_slop_patterns.py`, or it will only
ever apply to this repo.

- **Spatial copula / animated inanimates**: replace
  "lives in", "lives at", "sits at", "sits between", "stands
  as", "rests on", "rooted in", "nestled in", "serves as",
  "boasts", "marks" (a turning point), "represents" (a shift)
  with plain "is", "has", "uses", or delete. Heuristic: if
  the subject cannot literally do the verb, the verb is slop.
  The regex uses `lives?`, `sits?`, `stands?`, `rests?`,
  `dwells?`, which already matches the bare and plural forms:
  "the configs live in the repo root" and "adapters sit between
  the layers" fire the same as the inflected forms. No separate
  pattern is needed for them.
- **Anthropomorphism (non-human subjects)**: the spatial copula
  bullet covers putting a body somewhere. This covers giving code,
  systems, and documents mental states, volition, or bodies.
  Rewrite "the scheduler wants to", "the parser understands",
  "this module knows about", "the cache decides", "the type system
  tries to", "the compiler cares about", "the client refuses",
  "the handler reaches into", "the gateway speaks to" by naming
  the mechanism instead of the intent: "the scheduler runs these
  in order", "the parser accepts nested blocks". Medium
  confidence, surface rather than auto-rewrite: "is the seam" /
  "is the boundary" / "is the glue" (name what it does), "drives"
  with a non-human subject (use "controls", "sets", "determines"),
  "rides on top of" (use "runs on", "wraps"), and "a real fix" /
  "real work" (cut the modifier or give the number). Keep terms of
  art (observer, listener, supervisor, daemon, orphan, zombie,
  heartbeat, replica), human subjects, and API signatures
  (`Iterator::next`, `handler.handle`) untouched. The generalized
  agency verbs "handles", "manages", "owns", "talks to", "sees"
  are load-bearing in systems prose and are gated off by default.
  Detail: `Skill(scribe:slop-detector)` module
  `vocabulary-patterns.md`.
- **Negative parallelism (contrastive negation)**: rewrite
  "It's not X, it's Y", "It's X, not Y" (copula-led trailing,
  e.g. "It's a tool, not a toy"), "Y, not X" (bare trailing),
  "Not just X, but Y", "Not only X, but also Y", "No X. No Y.
  Just Z.", "No X, no Y, no Z", "Not because X. Because Y.",
  "And that's okay." Positively state Y; drop the X half. The
  copula-led trailing form is the one that survives casual
  proofreading because the opener reads as a plain definition.
- **Trailing contrastive negation**: the mid-sentence tail the
  `negative_parallelism` regex misses, because that one needs the
  sentence to end a word after "not". Four forms, high confidence:
  "X, not just Y" anywhere in the sentence, "isn't just X, but Y",
  "more than X, it's Y", and "not about X, it's about Y". Rewrite by
  stating the affirmed half and deleting the negated one. A negated
  half that carries a fact ("the probe does not run, because gemini
  authenticates by key") is deliberately unmatched.
- **Contrastive scaffold**: "does X rather than Y" and "does X
  instead of Y" as a definitional frame. Off by default and low
  confidence, and the reason is worth keeping: no source in the
  contrastive-negation literature names either connective, and this
  repository writes "rather than" 504 times and "instead of" 299,
  almost all correctly, these rule files included. The pattern is
  scoped to the verb-phrase form and leaves a noun comparison ("use rg
  rather than grep") untouched. Enable it for a documentation audit,
  surface every hit, never auto-rewrite. The negated form is different and is
  scored: `negated_alternative` matches a negation followed in the
  same clause by either connective ("never guesses instead of
  measuring", "does not retry rather than report"). A recommendation
  ("use rg rather than grep") has no negation and does not match.
- **Negative framing**: three shapes and a measure, all in
  `tier5`. **Litotes** (`not uncommon`, `not unlike`, `never fails
  to`, `not without merit`) says a positive thing through two
  negations; rewrite positively, high confidence. **Vacuous negation**
  (`cannot be overstated`, `not to be underestimated`, `it goes
  without saying`, `needless to say`, `no small feat`) claims weight
  and supplies none; delete it or state the consequence, high
  confidence. **Negative definition** (`doesn't handle X`, `does not
  support Y`, `is unable to`) describes behavior only as absence;
  rewrite to what the thing does. That third one is
  `default_enabled: false` and low confidence on purpose: precise
  negation is how contracts, invariants and trust boundaries are
  written, and these rule files are built out of "do not use for",
  "must not" and "never". Enable it for a documentation audit, surface
  every hit, and never auto-rewrite. Prohibitions and invariants are
  deliberately unmatched.

  For over-reliance rather than instances, `scribe.negation`
  `check_negation_density` reports the share of sentences carrying a
  negation marker against an advisory 35% bar, with an 8-sentence
  floor. It is a prompt to reread, never a merge gate.
