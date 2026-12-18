---
module: vocabulary-patterns
category: detection
dependencies: [Grep, Read]
estimated_tokens: 4000
---

# Vocabulary Pattern Detection

Comprehensive word and phrase lists for AI slop detection, organized by confidence level and category.

## Tier 1: Highest Confidence Words

These words appear dramatically more often in AI-generated text. Research shows some (like "delve") appeared 10-25x more frequently after 2023.

### Power Words (Overinflated Verbs)
```
delve, embark, unleash, unlock, revolutionize, spearhead,
foster, harness, elevate, transcend, forge, ignite,
propel, catalyze, galvanize, amplify,
underpin, unravel, demystify
```

### Sophistication Signals (False Depth)
```
multifaceted, nuanced, intricate, meticulous, profound,
comprehensive, holistic, robust, pivotal, paramount,
indispensable, quintessential,
invaluable, esteemed, unwavering, relentless, enlightening
```

### Metaphor Abuse
```
tapestry, beacon, realm, landscape, symphony, mosaic,
crucible, labyrinth, odyssey, cornerstone, bedrock,
linchpin, nexus, plethora
```

### Display Verbs
```
showcasing, exemplifying, demonstrating, illuminating,
underscoring, highlighting, epitomizing
```

## Tier 2: Medium Confidence Words

Context-dependent markers that become problematic in clusters.

### Transition Overuse
```
moreover, furthermore, indeed, notably, subsequently,
consequently, additionally, likewise, nonetheless,
henceforth, thereby, whereby
```

**Audit-mode note:** these transitions have a low
human citation rate (0.2%) relative to their keyword
match rate (0.5%). They appear in human prose too.
Treat a single match as noise; flag in clusters of 3+
per 500 words. Do NOT add "however", "thus", or
"hence" to this list: they keyword-match at 6.3% of
on-topic Reddit posts but are cited as a tell 0% of
the time (Reddit citation study, 2026).

### Hedging Stacks
```
potentially, typically, generally, arguably, presumably,
ostensibly, conceivably, seemingly, perhaps, might
```

### Intensity Words
```
significantly, substantially, fundamentally, profoundly,
dramatically, tremendously, remarkably, exceedingly,
immensely, vastly
```

### Business Jargon
```
leverage, synergy, optimize, streamline, scalability,
actionable, deliverables, stakeholders, bandwidth,
paradigm, disruptive, ecosystem
```

### Tech Buzzwords
```
cutting-edge, state-of-the-art, next-gen, AI-powered,
game-changing, innovative, transformative, seamless,
user-friendly, best-in-class, world-class
```

### Empowerment / Quantity Cliches
```
empower, empowering, myriad, plethora, navigate (as metaphor)
```

Notes:
- "navigate" is fine for actual UI/wayfinding; flag when used
  for non-spatial concepts ("navigate the complexities").
- "myriad" — replace with "many" plus a count if you have one.
- "empower" — replace with "let users" plus a verb.

## Tier 3: Phrase Patterns

### Vapid Openers (Score: 4)
```
"In today's fast-paced world"
"In an ever-evolving landscape"
"In the dynamic world of"
"In this digital age"
"As technology continues to evolve"
"In the realm of"
```

### Empty Emphasis (Score: 3)
```
"cannot be overstated"
"goes without saying"
"needless to say"
"it bears mentioning"
"of paramount importance"
"absolutely essential"
```

### Filler Phrases (Score: 2)
```
"it's worth noting that"
"it's important to understand"
"at its core"
"from a broader perspective"
"through this lens"
"when it comes to"
"at the end of the day"
"shed light on"
```

### RLHF Hedges (Score: 3 each)
```
"while it is true that"
"while it's true that"
"it could be argued that"
"it's worth mentioning that"
"it's worth pointing out"
```

Safety hedges AI uses to soft-pedal a claim instead of stating
it. Say the thing directly. Mirrors `phrases.rlhf_hedge` in
`data/languages/en.yaml`.

### Attribution Cliches (Score: 3)
```
"a testament to"
"serves as a reminder"
"stands as proof"
"speaks volumes about"
"a shining example of"
```

### Marketing/Sales Speak (Score: 4)
```
"look no further"
"unlock the potential"
"unleash the power"
"treasure trove of"
"game changer"
"take it to the next level"
"best kept secret"
```

### Travel/Place Cliches (Score: 4)
```
"nestled in the heart of"
"bustling streets"
"hidden gem"
"off the beaten path"
"steeped in history"
"a feast for the senses"
```

### Journey Metaphors (Score: 3)
```
"embark on a journey"
"navigate the complexities"
"pave the way"
"chart a course"
"at a crossroads"
```

## Tiers 4 and 5: Research-Validated and 2026 Markers

The 2025-2026 research markers, the 2026 cross-source patterns,
their detection regexes, and the Tier 5 false-positive exclusions
are in `research-markers.md`.

## Anthropomorphism (Issue #646)

Spatial copula catches one failure mode: putting a body somewhere.
The larger pattern is giving a non-human subject human mental
states, volition, or a body. "The scheduler wants to run these in
order" has no literal reading. A scheduler cannot want.

The category ships in three tiers because the verbs differ in how
often they carry a legitimate literal sense.

### High confidence (auto-flag)

Mental-state, volition, and body verbs: `knows`, `knows about`,
`understands`, `wants to`, `decides`, `thinks`, `believes`,
`remembers`, `forgets`, `learns`, `cares about`, `tries to`, `is
happy to`, `is aware of`, `agrees`, `refuses`, `is smart enough
to`, `reaches into`, `walks the`, `speaks to`.

Precision comes from the subject, not the verb. The regex requires
a determiner followed by a technical subject noun, so "The parser
understands nested blocks" fires while "She knows the codebase"
and "Users understand the tradeoff" do not. A pronoun or a human
role never precedes the verb in a match.

Rewrites name the mechanism instead of the intent:

| Anthropomorphic | Rewrite |
|-----------------|---------|
| The scheduler wants to run these in order | The scheduler runs these in order |
| The parser understands nested blocks | The parser accepts nested blocks |
| This module knows about the auth layer | This module imports the auth layer |
| The cache decides what to evict | The cache evicts by least-recent use |
| The type system tries to help you here | The type system rejects this call |

`expects` is deliberately absent from this tier. "The parser
expects a closing brace" is standard API prose, and no regex
separates that from the intent sense reliably enough to auto-flag.

### Medium confidence (surface, do not auto-rewrite)

| Pattern | Rewrite |
|---------|---------|
| `is the seam` / `is the boundary` / `is the glue` | Name what it does: "translates between storage and domain" |
| `drives` with a non-human subject | "controls", "sets", "determines" |
| `rides` / `rides on top of` | "runs on", "wraps", "uses" |
| `a real fix` / `real work` | Cut the modifier, or give the number that makes it real |

The `drives` and `rides` patterns carry the same determiner-plus-
noun subject guard, which keeps "He drives to work" and "She
drives the roadmap" out. `data-driven` and `data driven` use the
participle, so they never reach the pattern.

The `real` pattern uses an explicit allowlist of following nouns
(`fix`, `work`, `solution`, `answer`, `improvement`, `win`,
`difference`) rather than an exclusion list. That keeps "a real
number", "real time", "a real user", and "real data" from firing
without enumerating every literal domain use in advance.

### Low confidence (opt-in only)

`handles`, `manages`, `owns`, `talks to`, `sees`. These are load-
bearing in systems prose: "the service handles retries" has no
concise non-anthropomorphic rewrite. The category sets
`default_enabled: false`, so a routine sweep never reports them.
Request them explicitly:

```python
get_tier5_patterns(patterns, include_optional=True)
```

`default_enabled` is a separate axis from `confidence`. A low
confidence category is one whose hits need human judgment before a
rewrite, which is not the same as one too noisy to report at all.
The other low-confidence category, `contrastive_parallelism`, is
meant to be surfaced and keeps firing by default.

### Anti-goals

These never fire, enforced structurally by keeping them out of the
subject noun list rather than by a later exclusion pass:

- **Domain terms of art**: `observer`, `listener`, `supervisor`,
  `daemon`, `parent`/`child process`, `orphan`, `zombie`,
  `handshake`, `heartbeat`, `master`/`replica`. These name real
  concepts.
- **Human roles**: `reviewer`, `user`, `developer`, `maintainer`,
  `author`, `team`, `engineer`. Real people keep their verbs.
- **Standard API verbs in code and signatures**: `Iterator::next`,
  `Future::poll`, `handler.handle`. The category applies to prose
  only.
- Quoted text, changelog history, vendored and generated files,
  per `anti-goals.md`.

## Audit-Mode False-Positive Register (2026 Reddit Data)

Reddit corpus data (89,239 posts, 604 hand-audited) shows that
the highest keyword-match terms in AI-writing discourse have a
near-zero human citation rate as tells. This section documents
those terms so they are not mistakenly added to the detector or
over-weighted in audit findings.

**The core lesson:** keyword match rate and human citation rate
point in different directions for most vocabulary. Only em
dash, the diction-meme cluster, and direct boilerplate artifacts
have strong agreement between the two signals.

### Terms NOT in the detector (with justification)

Do not add these. They appear in AI-writing discourse because
authors use them, not because authors cite them as tells.

| Term | Keyword match% | Citation% | Reason |
|------|---------------:|----------:|--------|
| "however" / "thus" / "hence" | 6.3% | 0.0% | Ordinary connective prose |
| "nuanced" / "nuance" | 1.8% | 0.0% | Common critical vocabulary |
| "when it comes to" | 1.0% | 0.0% | Conversational filler humans use too |
| "utilize" | 0.3% | 0.0% | Formal register, not AI-exclusive |
| "embark" | 0.3% | 0.0% | Metaphor humans use |
| "navigate" (non-spatial) | 0.2% | 0.0% | Metaphor humans use |
| "ever-evolving" | 0.2% | 0.0% | Cliché, but human cliché |

### Terms in the detector with inflated confidence

These are in the detector but should be treated as triage hints
in audit mode, not primary findings. Their keyword match
over-counts because Reddit authors quote blocklists and parody
AI output rather than independently observing the tells.

| Term / cluster | Audit-mode confidence |
|----------------|-----------------------|
| delve, unleash, tapestry, game-changer, comprehensive, elevate | Medium (cluster of 3+ required for a finding) |
| moreover, furthermore, additionally | Low in isolation (0.2% citation); cluster only |
| robust | Low in isolation |

**Prevention mode is different.** In prevention mode
(agent-generated prose under review), these words are still
findings. The goal is zero AI fingerprinting, not forensic
proof of authorship. The distinction:

- **Audit mode** (forensic, applied to existing prose):
  a single vocabulary hit is a triage hint. Multiple tiers
  hitting together make a finding.
- **Prevention mode** (newly generated prose):
  any Tier 1 or Tier 3 phrase is a finding regardless of
  citation rate, because agents should not default to these
  words even if humans sometimes do.

## Detection Regex Patterns

For automated scanning:

```python
TIER1_PATTERNS = [
    r"\bdelve\b",
    r"\bembark\b",
    r"\btapestry\b",
    r"\brealm\b",
    r"\bbeacon\b",
    r"\bmultifaceted\b",
    r"\bpivotal\b",
    r"\bnuanced\b",
    r"\bmeticulous(?:ly)?\b",
    r"\bintricate\b",
    r"\bshowcasing\b",
    r"\bleveraging\b",
    r"\bstreamline\b",
    r"\bunleash\b",
]

TIER1_NEW_PATTERNS = [
    r"\bunderscore[sd]?\b",
    r"\bbolster\b",
    r"\bfoster\b",
    r"\billuminat[es]\b",
    r"\belucidat[es]\b",
    r"\bgrapple\b",
    r"\breimagin[es]\b",
    r"\bintertwine[ds]?\b",
    r"\bexemplif(?:y|ies)\b",
    r"\bseamless(?:ly)?\b",
    r"\binvaluable\b",
    r"\bvibrant\b",
    r"\binterplay\b",
    r"\bfacet[s]?\b",
    r"\bendeavor[s]?\b",
    r"\baptly\b",
    r"\btirelessly\b",
    r"\bvividly\b",
]

PHRASE_PATTERNS = [
    r"in today's fast-paced",
    r"cannot be overstated",
    r"it's worth noting",
    r"at its core",
    r"a testament to",
    r"unlock the (?:full )?potential",
    r"embark on (?:a |the )?journey",
    r"nestled in the heart",
    r"treasure trove",
    r"game[- ]changer",
    r"it's important to (?:note|remember|understand) that",
    r"generally speaking",
    r"from a broader perspective",
    r"one might argue",
    r"it could be said",
    r"there is growing evidence",
    r"areas for improvement",
    r"invaluable resource",
    r"underscores the importance",
]

# Conclusion starters (check first word of last paragraph)
CONCLUSION_STARTERS = [
    r"^Overall,",
    r"^In conclusion,",
    r"^In summary,",
    r"^Ultimately,",
    r"^To sum up,",
]

# Co-occurrence test: 5+ of these in one paragraph = strong signal
HIGH_FREQ_SHIFT_WORDS = [
    "across",
    "additionally",
    "comprehensive",
    "crucial",
    "enhancing",
    "exhibited",
    "insights",
    "notably",
    "particularly",
    "within",
]
```

## False-Positive Exclusions

Always define what to detect AND what to ignore.
Flagging legitimate usage erodes trust in the detector.

### Word-Level Exclusions

| Word | Skip When | Flag When |
|------|-----------|-----------|
| delve | Technical deep-dive, data analysis | Generic "delve into the topic" |
| leverage | Physics, mechanics, finance (actual leverage) | Business jargon substitute for "use" |
| robust | Engineering specs, statistical methods | Marketing claims, feature descriptions |
| seamless | Measured UX testing results with data | Feature descriptions without evidence |
| journey | Actual travel, user journey maps with data | Metaphor for any process or experience |
| comprehensive | Describing verified 100% coverage | Filler adjective for any collection |
| nuanced | Academic analysis with cited evidence | Flattery or vague praise |
| foster | Childcare, horticulture, proper nouns | Generic "foster collaboration/innovation" |
| landscape | Geography, actual visual design | "the AI landscape", "competitive landscape" |
| ecosystem | Biology, verified platform with APIs | Vague reference to any group of things |
| insights | Data analysis with specific findings | "provides valuable insights" (padding) |
| dynamic | Physics, runtime behavior (code) | Filler adjective for any changing thing |

### Phrase-Level Exclusions

| Phrase | Skip When | Flag When |
|--------|-----------|-----------|
| "at its core" | Describing actual CPU/kernel internals | Filler for "basically" |
| "it's worth noting" | Preceding a genuine caveat with evidence | Preceding obvious information |
| "generally speaking" | Qualifying a statistical claim | Hedging an opinion |
| "areas for improvement" | Formal performance review documents | Avoiding saying "problems" or "bugs" |

### Structural Exclusions

Do not flag these as slop even if they match patterns:

- **Quoted text**: Content inside blockquotes or citation marks
- **Code examples**: Technical terms inside backticks or code blocks
- **Proper nouns**: Product names, titles, organizations
- **Direct citations**: Attributed quotes from named sources
- **Glossary definitions**: Defining a term that happens to be a slop word
- **Changelogs**: Version history entries using standardized language
- **Generated output**: Content explicitly marked as AI-generated for comparison

## Scoring Formula

```python
def calculate_vocabulary_score(text, word_count):
    tier1_matches = count_tier1_matches(text)
    tier2_matches = count_tier2_matches(text)
    phrase_matches = count_phrase_matches(text)

    raw_score = (tier1_matches * 3) + (tier2_matches * 2) + (phrase_matches * 3)
    normalized = (raw_score / word_count) * 100

    return min(10.0, normalized)  # Cap at 10
```
