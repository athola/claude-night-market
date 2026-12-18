---
module: research-markers
category: detection
dependencies: [Grep, Read]
estimated_tokens: 3800
---

# Research-Validated and 2026 Markers

Tier 4 and Tier 5 of the vocabulary catalog: markers drawn from
2025-2026 detection studies, the 2026 cross-source patterns, their
regexes, and the Tier 5 false-positive exclusions. Tiers 1-3, the
anthropomorphism tiers, and the general scoring formula are in
`vocabulary-patterns.md`.

## Tier 4: Research-Validated Markers (2025-2026)

From peer-reviewed studies on AI text detection (PMC12219543, arXiv
2503.01659v1).

### High-Frequency Shift Words

These common words had the largest frequency increase in post-ChatGPT text.
Individually unremarkable; their co-occurrence is the signal.

**10-word co-occurrence test** (5+ in a single paragraph = strong signal):
```
across, additionally, comprehensive, crucial, enhancing,
exhibited, insights, notably, particularly, within
```

### New Verbs (Score: 3 each)
```
underscore(s), bolster, foster, harness, illuminate,
elucidate, grapple, reimagine, intertwine, exemplify,
evoke, emulate, transcend, unravel
```

Note: "underscores the importance" is a near-diagnostic construction (13.8x
human baseline frequency).

### New Adjectives (Score: 2-3 each)
```
seamless, invaluable, dynamic, whimsical, vibrant,
timeless, sustainable (outside environmental context)
```

### New Adverbs (Score: 2 each)
```
aptly, tirelessly, seamlessly, vividly
```

### New Nouns (Score: 2 each)
```
interplay, facet, symphony (metaphorical), endeavor,
synergy, insights (as padding: "provides valuable insights")
```

### Hedging Constructions (Score: 2-3 each)
```
"It's important to note that"
"It's important to remember that"
"Generally speaking"
"To some extent"
"From a broader perspective"
"One might argue that"
"It could be said that"
"There is growing evidence that"
```

### Conclusion Starters (Score: 2 each)
```
"Overall, "
"In conclusion, "
"In summary, "
"Ultimately, "
"To sum up, "
```

These overwhelmingly start AI conclusions. Human writers end with specifics,
callbacks, or questions.

### Sycophantic Positivity (Score: 3 each)
```
"areas for improvement" (avoids saying "problems")
"invaluable resource"
"exceptional"
"remarkable"
```

AI text is measured at 50% more sycophantic than human text (Georgetown AI
Sycophancy Research, 2025).

## Tier 5: 2026 Patterns (Wikipedia, Field Guide, Stop-Slop)

These patterns crystallized in cross-source agreement during
early 2026. Wikipedia's *Signs of AI writing*, the Algorithmic
Bridge *10 Signs*, the Ignorance.ai *Field Guide to AI Slop*,
and Hardik Pandya's *Stop Slop* Claude skill all converge on
the same shapes. Treat them as Tier-1 weight when they appear.

### Copula-Avoidance Verbs (Score: 3 each)

AI substitutes weighty verbs for plain "is/are" to inject
false gravitas. The hallmark is a verb whose subject is
inanimate. *Wikipedia: "Avoidance of is/are."*

```
serves as, stands as, marks, represents, embodies,
constitutes, lives in, lives at, sits at, sits between,
sits within, rests on, rooted in, anchored in,
nestled in, situated at, exists at, dwells in,
boasts, features, maintains, offers, encompasses
```

| Pattern | Why it's slop | Human alternative |
|---------|---------------|-------------------|
| "The skill lives in `plugins/scribe/`" | A skill does not live | "The skill is in `plugins/scribe/`" |
| "The cache sits between the API and DB" | The cache does not sit | "The cache is between the API and DB" |
| "This serves as a foundation for X" | "Is" works | "This is the foundation for X" |
| "The function rests on three invariants" | Functions do not rest | "The function depends on three invariants" |
| "The library boasts 50 features" | Libraries cannot boast | "The library has 50 features" |
| "The framework stands as a testament to Y" | Frameworks do not stand | "The framework shows Y" or delete |

**Detection rule:** if the subject is inanimate and the verb
is one above (other than "is", "are", "has", "contains",
"depends on", "uses"), flag.

### Throat-Clearing Openers (Score: 3 each)

Discourse markers AI uses to *appear* conversational without
saying anything. *Stop-Slop catalog, Hardik Pandya 2026.*

```
"Here's the thing,"
"Look,"   (sentence opener)
"So,"     (sentence opener, when not contrastive)
"The thing is,"
"Let that sink in."
"The uncomfortable truth is"
"This matters because"
"To be clear,"
"Let me explain."
"Here's what I mean:"
"Bear with me."
"Let's dive in" / "Let me dive into"
"Picture this:" / "Imagine a world where"
"In this article/guide, we will..."
"This article aims to..."
"Here's what nobody tells you"
```

These open paragraphs where the substance should. Delete and
start at the substantive content.

### Performative Honesty (Score: 3 each)

"Honest X" headline framings and adverbial honesty markers:
manufactured authenticity. Affiliate-SEO trope amplified by AI
content farms. Adverbial forms flagged across 2026 discourse.
Mirrors `tier5.performative_honesty` in `data/languages/en.yaml`.

```
"to be honest," / "in all honesty," / "truth be told,"
"if I'm (being) honest," / "let's be honest,"
"honestly,"  (sentence-initial)
"full disclosure,"
"An Honest Review/Take/Assessment of"
"The Honest Truth About"
"My Honest Results/Take/Review/Experience"
"Honest Take on"
"Real talk:"
"Here's the truth"
"Let me be clear"
```

False positives: dialogue, opinion prose, and affiliate-SEO
titles use these genuinely. The regex scopes to framing nouns
(review/take/truth) and discourse-marker forms so "an honest
mistake" and "an honest answer" pass. High confidence per the
2025-2026 update. Disable via `.slop-config.yaml` in dialogue-
heavy or review content.

### Sophistication Markers ("prior art", Score: 3 each)

Collocations AI reaches for to sound rigorous in non-academic
prose. This is an emerging tell. "prior art" itself is
single-source (Reddit r/ClaudeAI). The adjacent cliches are
stronger. Mirrors
`tier5.sophistication_marker` in `data/languages/en.yaml`.

```
"survey the prior art"
"benefit from (the) prior art"
"prior art in this/our space"
"standing on the shoulders of"
"a rich/extensive body of work"
"building on (the) prior/existing work"
"state of the art"
```

Bare "prior art" is NOT matched, so legitimate patent prose
("the examiner cited prior art", "run a prior art search") and
academic novelty claims pass. High confidence per the 2025-2026
update. IP-adjacent repos can disable via `.slop-config.yaml`.

### Loop/Signal/Cascade Vocabulary (Score: 2-3 each)

Post-2025 AI develops a fondness for systems-theory-flavored
nouns. *George Kao, April 2026.* Individually unremarkable;
clustered they signal generated text.

```
loop, signal, cascade, drift, ripple, surface (as verb),
unpack (as verb), surface (as verb meaning "reveal"),
quiet/quietly (as evaluative adjective: "a quiet shift"),
sharp (as evaluative: "a sharp framing"),
fresh (as evaluative: "a fresh take")
```

| Phrase | Flag when |
|--------|-----------|
| "unpack this" | "unpack" used metaphorically; "explain" works |
| "surface the issue" | "raise" or "report" works |
| "a quiet shift" | evaluative; describe the shift instead |
| "the signal here is" | "the point is" works |
| "a feedback loop" | flag in non-control-theory prose |

The metaphorical framings are enforced as `tier5.loop_vocabulary`
in `data/languages/en.yaml` at medium confidence, so they are
surfaced for a human rather than auto-rewritten: the literal
senses ("unpacks the tuple", "the exposed surface") are common
in technical prose and must pass.

### Significance & Legacy Cluster (Score: 3 each)

AI over-narrates importance. *Wikipedia, OliviaCal 2026.*

```
"stands as a testament to"
"marks a turning point"
"represents a shift"
"key turning point"
"focal point"
"indelible mark"
"deeply rooted"
"setting the stage for"
"contributing to the"
"shaping the future of"
"reflects broader"
"plays a key role in"
"plays a pivotal role"
"underscores the importance of"
```

Pattern: any sentence whose entire job is to assert that the
subject *matters*, without saying what it does. Cut the
sentence; the surrounding facts carry significance better.

The high-confidence collocations are enforced as
`tier5.significance_cluster` in `data/languages/en.yaml`, so
they are detected in any repository the analyzer runs against
rather than only where a project rule repeats them. The regexes
anchor on the full phrase, so literal uses ("a last will and
testament", "setting the stage lights") do not fire.

### Notability & Attribution Inflation (Score: 2-3 each)

Post-GPT-5 patterns that overstate sourcing. *Wikipedia 2026
update.*

```
"independent coverage"
"covered by multiple outlets"
"active social media presence"
"written by a leading expert"
"profiled in"
"industry reports indicate"
"observers have cited"
"experts argue"
"several sources / publications"
```

Especially common in AI-generated bios and READMEs claiming
unverified third-party validation.

### Abstraction-Trap Adjectives (Score: 2-3 each)

The Algorithmic Bridge "Abstraction Trap": prefer concrete
over abstract. Flag when a sentence is *unvisualizable*.

```
foundational, conceptual, structural (as adjective),
strategic, holistic, systemic, principled,
foundational (repeat), underlying (as adjective filler)
```

### Negative Parallelism Phrases (Score: 4 each)

The strongest 2026 prose tell. Flagged independently by
Wikipedia, OliviaCal, ContentBeta, Stop-Slop, and George Kao.

```
"It's not X, it's Y"
"It's not just X, it's Y"
"Not just X, but Y"
"Not only X, but also Y"
"No X. No Y. Just Z."
"No X, no Y, no Z"
"Y, not X" (trailing corrective negation)
"Not because X. Because Y."
"X. That's it. That's the Y."
"Not a X, not a Y, just a Z"
"And that's okay."
```

Structural fingerprint, not just a phrase. See
`structural-patterns.md` for full detection. Listed here so
vocabulary scans surface the lexical version.

This is the **contrastive negation** half of the broader
**contrastive parallelism** (antithesis) family. The affirmative
half ("Less X, more Y"; "Where others X, we Y") has no "not"
anchor and is detected structurally; see
`structural-patterns.md` § Contrastive Parallelism. Avoid both
in all but the most necessary cases.

## Tier 5 Detection Regex Patterns

```python
TIER5_COPULA_PATTERNS = [
    r"\b(?:lives?|sits?|stands?|rests?|dwells?)\s+(?:in|at|on|between|within|atop)\b",
    r"\bserves?\s+as\b",
    r"\bmarks?\s+(?:a|the|an)\s+(?:turning|pivotal|key|defining)\b",
    r"\brepresents?\s+(?:a|the|an)\s+(?:shift|transformation|paradigm)\b",
    r"\b(?:rooted|anchored|nestled|situated)\s+in\b",
    r"\bboasts?\s+(?:a|an|the|over|more than)\b",
]

TIER5_THROAT_CLEARING = [
    r"^Here's the thing,",
    r"^Look,\s+[A-Z]",
    r"^So,\s+[A-Z]",
    r"^The thing is,",
    r"\bLet that sink in\b",
    r"^The uncomfortable truth is",
    r"\bThis matters because\b",
    r"^Let me explain\.",
    r"^Bear with me\.",
    # 2025-2026 additions (mirror en.yaml tier5.throat_clearing)
    r"\blet(?:'s| me) dive (?:right )?in\b",
    r"\bpicture this\b",
    r"\bimagine (?:a world where|this)\b",
    r"\bin this (?:article|post|guide), we will\b",
    r"\bthis (?:article|post) aims to\b",
    r"\bhere's what nobody tells you\b",
]

TIER5_NEGATIVE_PARALLELISM = [
    # "It's not X, it's Y" — X can be multi-word (e.g., "a tool")
    r"\bIt's not [\w\s]+?,\s+it's \w+",
    r"\bNot just \w+,?\s+but (?:also )?\w+",
    r"\bNot only \w+,?\s+but (?:also )?\w+",
    r"\bNo \w+\.\s+No \w+\.\s+Just \w+",
    # Comma-joined variant: "No X, no Y, no Z"
    r"\bNo \w+,\s+no \w+(?:,\s+no \w+)*",
    # Trailing corrective negation: "Y, not X." -> "Y instead of X"
    r"\b\w+,\s+not\s+(?:just\s+)?\w+[.!?]",
    r"\bNot because \w+\.\s+Because \w+",
    r"\.\s+That's it\.\s+That's the\b",
    r"\bAnd that's okay\.",
]

TIER5_LOOP_VOCAB = [
    r"\bunpack (?:this|that|the)\b",
    r"\bsurface (?:the|a) (?:issue|question|tension|point)\b",
    r"\ba quiet (?:shift|revolution|change|moment)\b",
    r"\bthe signal (?:here|is)\b",
    r"\ba sharp (?:framing|take|distinction)\b",
]

TIER5_SIGNIFICANCE = [
    r"\bstands? as a testament to\b",
    r"\bmarks? a turning point\b",
    r"\brepresents? a (?:shift|transformation)\b",
    r"\bindelible mark\b",
    r"\bdeeply rooted\b",
    r"\bsetting the stage for\b",
    r"\bshaping the future of\b",
    r"\breflects broader\b",
    r"\bplays? a (?:key|pivotal|crucial) role\b",
    r"\bunderscores? the importance\b",
]

TIER5_PERFORMATIVE_HONESTY = [
    r"\bto be honest[,.]?\b",
    r"\bin all honesty[,.]?\b",
    r"\btruth be told[,.]?\b",
    r"\bif i(?:'m| am) (?:being )?honest\b",
    r"\blet(?:'s| us) be honest\b",
    r"\bhonestly,",
    r"\bfull disclosure[,.]?\b",
    r"\ban honest (?:review|take|assessment|conversation|look)\b",
    r"\bthe honest truth about\b",
    r"\bmy honest (?:results|take|review|experience|opinion)\b",
    r"\bhonest take (?:on|about)\b",
    r"\breal talk:",
    r"\bhere's the truth\b",
    r"\blet me be clear\b",
]

TIER5_SOPHISTICATION_MARKER = [
    r"\b(?:survey|surveying|surveys) (?:the )?prior art\b",
    r"\bbenefit from (?:the )?prior art\b",
    r"\bprior art in (?:this|the|our) (?:space|field|area|domain)\b",
    r"\b(?:stand|stands|standing) on (?:the )?shoulders of\b",
    r"\b(?:rich|extensive|vast|growing) body of (?:work|prior research|literature)\b",
    r"\bbuilding on (?:the )?(?:prior|existing|previous) work\b",
    r"\bstate of the art\b",
]

TIER5_PARTICIPIAL_TAIL = [
    r",\s+highlighting\b",
    r",\s+showcasing\b",
    r",\s+underscoring\b",
    r",\s+paving the way for\b",
    r",\s+demonstrating\b",
    r",\s+proving that\b",
    r",\s+reinforcing\b",
    r",\s+enabling\b",
]

TIER5_EMPHASIS_CRUTCH = [
    r"\bfull stop\.",
    r"\bmake no mistake\b",
    r"\bread that again\.?",
    r"\bmark my words\b",
]
```


## Tier 5 False-Positive Exclusions

| Pattern | Skip when | Flag when |
|---------|-----------|-----------|
| "lives in" | Describing actual habitation ("the daemon lives in `/run`") | Files, skills, modules, abstractions "living" |
| "sits at" | Physical seating | Anything non-physical "sitting" |
| "serves as" | Military, restaurant, sports context | Abstractions "serving as" anything |
| "Look," | Inside dialogue or transcripts | Author voice outside quotation |
| "unpack" | Actual unpacking (luggage, archives) | Metaphorical use for "explain" |
| "rooted in" | Botanical, etymological | Abstract concepts "rooted" |
| "loop" | Code loops, control structures | "feedback loop" as metaphor |
| "signal" | Telecom, statistics, signals.h | Evaluative use ("the signal here is") |

### Excluded: Not Slop (2026 research)

These read like tells but are human discourse terms, not AI-
distinctive. The 2025-2026 research explicitly ruled them out.
Do not add them to the detector:

- `permissionless` / `permissionless innovation`: a real tech-
  policy term used by humans, not an AI fingerprint.
- `vibe shift`: mainstream cultural-discourse term (human use).
- `hyperstitious slur`: a label used *about* slop, not *in* it.
- bare `slop` self-reference: humans use the word more than AI.
