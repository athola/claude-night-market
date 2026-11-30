---
paths:
  - "plugins/scribe/**"
  - "scripts/slop_score.py"
  - ".slop-config.yaml"
  - "plugins/hookify/**"
  - "plugins/imbue/hooks/**"
---

# Slop: tier 5 pattern rationale, part 2

Continues `patterns-negation.md`; each category is a `tier5.*` section
in `plugins/scribe/data/languages/en.yaml`.

- **Temporal residue**: session state leaking into a file that
  documents current state. "This used to be an int field", "replaces
  the old handler", "no longer a tuple": the change event, written
  where the reader came for the thing as it is. Anthropic issue #65961
  names the mechanism, describing comments that make "references to
  the chat with Claude itself, leaking its chain of thoughts". Rewrite
  to the current state and let the commit message carry the change.

  The scope matters more than the patterns here, and it is the reason
  this ships opt-in and low confidence. Residue is temporal narration
  in **interface** documentation. The same words in **rationale**
  documentation are correct, and two of these rule files require them:
  `bounded-autonomy.md` asks a constraint to cite its incident, and
  `prefer-invariants-over-fallbacks.md` asks a guard to name the
  failure it defends. No regex separates the two. Of 458 hits measured
  over git-tracked files, 28.8% are in a CHANGELOG, an ADR, or a test
  docstring, where narrating history is the whole job. Enable the
  category when auditing a README, a public docstring, or a field
  comment. Surface every hit and never auto-rewrite.

  **The register split is not a style preference.** Naming what was
  skipped is required of an operator reply and a completion report, by
  the harness and by `Skill(imbue:proof-of-work)`, which asks for
  BLOCKED work to be stated. A blanket rule against saying what was
  not done contradicts the harness and loses to it, which is what the
  practitioner reports behind this category describe. A file has no
  session to report on. The rule applies to written artifacts and
  stops there. Same resolution `ste-for-operator-and-procedures.md`
  performs for sentence length: by scope, not by precedence.

  The deterministic half is `vow_no_edit_narration.py`, a PreToolUse
  hook over inserted text only, carrying the two patterns that match
  nothing committed here today outside the three files that define them.
  It warns by default;
  `VOW_SHADOW_MODE=0` makes it block. The instruction above is the
  probabilistic half, and the evidence says a rule alone does not hold.

- **Contrastive parallelism (affirmative antithesis)**: the
  same scaffold without a "not" anchor. Rewrite "Less X,
  more Y", "Where others X, we Y", subject-swap clauses
  ("Humans propose; machines dispose"), "Old way: X. New
  way: Y.", and chiasmus. Avoid both contrastive forms in
  all but the most necessary cases: keep one only when the
  contrast is load-bearing and survives removal. Subject-swap
  and chiasmus are judgment-level; surface, do not
  auto-rewrite. Leave `Before:`/`After:` code-example labels
  alone.
- **Throat-clearing openers**: delete "Here's the thing,",
  "Look,", "So," (non-contrastive), "The thing is,", "Let
  that sink in.", "The uncomfortable truth is", "Let me
  explain.", "Bear with me.", "Let's dive in", "Picture
  this:", "Imagine a world where", "In this article, we
  will", "This article aims to", "Here's what nobody tells
  you". Start at the substantive content.
- **Three-fragment burst**: collapse "Focused. Aligned.
  Measurable." → "Focused, aligned, and measurable." Or
  rewrite as a complete sentence with content.
- **Significance cluster**: cut "stands as a testament to",
  "marks a turning point", "indelible mark", "deeply rooted",
  "setting the stage for", "shaping the future of",
  "underscores the importance", "plays a pivotal role". The
  surrounding facts carry significance better.
- **Invisible Unicode**: delete zero-width spaces, soft hyphens,
  directional marks, bidi overrides and isolates, word joiners,
  invisible math operators, noncharacters, and tag characters. A
  defect rather than a tell, and the three defects differ. A bidi
  override renders one order and compiles in another, which is the
  Trojan Source attack. A tag character has no glyph, which makes it
  a carrier for text aimed at a model rather than a person. A
  zero-width space breaks an exact-match assertion, a YAML key or a
  grep pattern, and shows nothing in the diff that added it. High
  confidence, and the only category scanned inside code blocks:
  blanking a fence suits a vocabulary rule and defeats this one,
  because the fence is where the attack hides. The emoji joiners are
  deliberately unmatched, since U+200D and U+FE0F build ordinary
  emoji sequences and U+200C is required in Persian and several
  Indic scripts. `--audit` prints each hit as `<U+XXXX>`. Echoing
  the match would print a blank where the evidence goes.
- **Smart quotes outside code blocks**: replace `"`/`"`
  with `"` and `'`/`'` with `'` in technical prose.
- **Semicolon splice**: a semicolon joining two independent
  clauses ("The system is fast; it scales") is a sophistication
  marker. Split into two sentences or join with "and" or
  "but". Keep the semicolon only when a list's items carry
  internal commas. The splice with no comma on either side is
  scored. A comma-bearing list is not matched at all.
- **Over-explained fixes**: narration wrapped around a change,
  in place of the change. "In order to", "this ensures that",
  "this means that", "the reason for this is", "which allows
  us to", "it is important to note that". State the defect and
  what changed, then stop. A changelog entry or commit body
  that explains its own reasoning at length costs the reader
  more than the change it describes. Off by default and low
  confidence: "in order to" is correct in a sentence that
  genuinely states a purpose, and the line between rationale
  and narration is a judgment. Enable it when auditing
  changelogs, commit bodies, and PR descriptions. The judgment
  half belongs to document economy's sentence-weight check.
  This is the lexical half.
- **Consequence tail (", so")**: "X, so Y" and "X, so that Y"
  attach a consequence to every fact. Commit bodies here went
  from none per 1000 words in January 2026 to 8.9 in September,
  and the book holds 0.18. Rewrite in this order: delete the
  consequence when the reader can infer it, split it into its
  own sentence, lead with the cause, or name the mechanism.
  "So that" stating a purpose takes no comma and is not
  matched. `tier5.so_connective` is medium confidence and never
  scored. `scribe.connectives.check_so_density` reports a page
  above 2.0 per 1000 words through `--audit`. Detail:
  `Skill(scribe:slop-detector)` module `structural-patterns.md`.
- **Loop/cascade vocabulary**: replace "unpack" (verb,
  metaphor) with "explain"; "surface" (verb, metaphor) with
  "raise" or "report"; "a quiet shift" with the named shift;
  "the signal here is" with "the point is".
- **Performative honesty**: rewrite "to be honest,", "in all
  honesty,", "Honestly,", "full disclosure,", "Let me be
  clear", "Real talk:", and "Honest X" headline framings
  ("An Honest Review", "The Honest Truth About", "My Honest
  Results"). Manufactured authenticity. Scoped to framing
  nouns so "an honest mistake" passes. High confidence.
- **Sophistication marker ("prior art")**: rewrite "survey
  the prior art", "benefit from prior art", "prior art in
  this space", "standing on the shoulders of", "a body of
  work", "building on prior work", "state of the art" when
  used to sound rigorous in non-academic prose. Bare "prior
  art" in a patent or academic context is NOT slop. The
  collocation is. High confidence. Disable the category in
  IP-adjacent repos.
- **Participial tail**: rewrite comma-led fake-analysis
  tack-ons: ", highlighting", ", showcasing", ",
  underscoring", ", paving the way for", ", demonstrating",
  ", proving that". State the consequence in a new sentence
  instead.
- **Emphasis crutch**: delete "Full stop.", "Make no
  mistake", "Read that again.", "Mark my words". These stamp
  authority or drama without adding information.
