---
module: shape-patterns
category: detection
dependencies: [Bash, Grep]
estimated_tokens: 4000
---

# Sentence and Document Shape Detection

Rhythm and shape tells at the sentence, paragraph, and document
level: triads, uniform sentence and paragraph length, bullet
density, essay templates, participial tails, emphasis crutches,
spatial copulas, fragment bursts, sycophancy, and fluent-but-empty
prose. The spatial-copula, fragment-burst, and emphasis regexes are
mirrored in `data/languages/en.yaml` § `tier5`. The negation and
contrast family, the `, so` consequence tail, and the structural
score are in `structural-patterns.md`.

## Tricolon Detection (Rule of Three)

AI produces groups of three with suspicious frequency:
both alliterative tricolons and structurally parallel
triads. Reddit citation data (2026) puts this at 1.2%
of audited posts, likely under-ranked because auditors
flag it in prose ("uses three-part structures
constantly") rather than in keyword searches.

Pattern examples:
- "clear, concise, and compelling" (alliterative)
- "fast, flexible, and free"
- "robust, reliable, and resilient"
- "It's fast. It's cheap. It's reliable." (three-fragment burst)
- "We tackle speed, cost, and quality" (reflexive tripling)

Detection approach:
```python
# Look for: adjective, adjective, and adjective
tricolon_pattern = r"\b(\w+), (\w+),? and (\w+)\b"
# Flag if words share first letter or similar endings

# Count three-item lists of any kind per 500 words
# > 2 triads in 500 words: signal (humans use one or two,
#   not reflexively every paragraph)
```

**Audit-mode threshold:** 2+ triads per 500 words is a
signal. 4+ is a strong AI signal. See also
`## Three-Fragment Burst` for the short-sentence variant.

## Sentence Length Uniformity

Human writing varies naturally. AI tends toward medium-length sentences.

```python
def sentence_uniformity(sentences):
    lengths = [len(s.split()) for s in sentences]
    mean = sum(lengths) / len(lengths)
    variance = sum((l - mean) ** 2 for l in lengths) / len(lengths)
    std_dev = variance**0.5
    return std_dev


# std_dev < 5: Suspicious uniformity
# std_dev 5-15: Normal variation
# std_dev > 15: High variation (human)
```

## Paragraph Symmetry

AI produces "blocky" text with uniform paragraph lengths.

```bash
# Check paragraph length distribution
awk '/^$/{if(p)print p; p=0; next}{p+=NF}END{print p}' file.md | sort -n | uniq -c
```

If most paragraphs cluster around the same length (e.g., 40-60 words), flag as AI signal.

## Bullet-to-Prose Ratio

AI defaults to bullet points, especially with emojis.
Reddit citation data (2026) puts excessive bullet use
at 1.7% of audited posts (#6 most-cited tell),
with both keyword and citation passes in agreement.
"5 ways to…" / "7 signs…" scaffolding reads as AI
even when the content is original.

```bash
# Count bullet lines vs total lines
if command -v rg &>/dev/null; then
  bullet_lines=$(rg -c '^\s*[-*]' "$file" || echo 0)
else
  bullet_lines=$(grep -c '^\s*[-*]' "$file" || echo 0)
fi
total_lines=$(wc -l < "$file")
ratio=$((bullet_lines * 100 / total_lines))
```

| Ratio | Signal |
|-------|--------|
| 0-30% | Normal |
| 30-50% | Elevated |
| 50-70% | High (check context) |
| 70%+ | Very high AI signal |

**Emoji bullets** (lines starting with emoji) in
technical documentation are a strong AI tell.

**Numbered "N things" listicles** ("5 ways to…",
"7 signs you might be…") are a format tell
independent of bullet count. Flag when the heading
encodes a count and the body is pure bullets.

## Five-Paragraph Essay Structure

AI defaults to intro, three body sections, and conclusion
recap. Reddit citation data (2026) puts this at 2.5% of
audited posts, the #5 most-cited tell. Auditors
noted it is likely under-counted (keyword regex at 0.5%
badly under-catches it because "formulaic-ness" requires
reading the whole structure). The signal is structural,
not lexical. A sentence-level scan will miss it.

Check for:
1. Opening paragraph that restates the prompt or question
2. Exactly three distinct middle sections
3. Closing paragraph that summarizes without adding new
   information ("in conclusion, we have explored...")

The "in conclusion" closer is the lexical handle
(detected in `research-markers.md` Tier 4). When
combined with opener-restates-prompt and three-body,
treat as a confirmed pattern regardless of vocabulary.

## Perfect Grammar Signals

| Pattern | Human Range | AI Signal |
|---------|-------------|-----------|
| Contractions | Common | Rare/absent |
| Oxford commas | Variable | Always present |
| Typos | Occasional | None |
| Sentence fragments | Present | Rare |
| Starting with "And" or "But" | Common | Rare |

## Register Uniformity

Human writing shifts between abstract and concrete, formal and casual. AI maintains consistent register throughout.

Check for:
- Absence of colloquialisms
- No slang or informal expressions
- Uniform formality level across all sections

## Participial Phrase Tail-Loading

AI appends present participial (-ing) phrases to sentence ends at 2-5x the human rate (Wagner 2025).

Pattern: `[Main clause], [present participle] [detail].`

Examples:
- "The team developed a framework, **enabling** researchers to analyze data."
- "The policy was implemented, **marking** a shift in approach."
- "She published findings, **contributing** to the body of research."

```python
# Detect sentences ending with ", [word]-ing ..."
participial_tail = r",\s+\w+ing\s+[\w\s]+\.$"
# 3+ matches in a paragraph is a strong signal
```

The generic detector catches any comma-led `-ing` tail. The
runtime also pins the highest-signal specific words in
`tier5.participial_tail` (`data/languages/en.yaml`):
`, highlighting`, `, showcasing`, `, underscoring`,
`, paving the way for`, `, demonstrating`, `, proving that`,
`, reinforcing`, `, enabling`. These fake-analysis tack-ons are
high-confidence. Flag any match.

| Count per 500 words | Signal |
|---------------------|--------|
| 0-1 | Normal |
| 2-3 | Elevated |
| 4+ | Strong AI signal |

## Emphasis Crutches

Manufactured-importance terminators AI stamps onto a sentence to
inject authority or drama. Mirrors `tier5.emphasis_crutch` in
`data/languages/en.yaml`.

| Phrase | Why it's slop |
|--------|---------------|
| "Full stop." | Pseudo-authoritative period-stamp |
| "Make no mistake" | Dramatic-declarative throat-clearing |
| "Read that again." | Emphasis crutch for a stat |
| "Mark my words" | Prophetic-authority filler |

```python
TIER5_EMPHASIS_CRUTCH = [
    r"\bfull stop\.",
    r"\bmake no mistake\b",
    r"\bread that again\.?",
    r"\bmark my words\b",
]
```

## "From X to Y" Range Construction

AI uses this template to express scope at much higher rates than human writers.

Examples:
- "From bustling cities to serene landscapes"
- "From beginners to experts"
- "From ancient traditions to modern innovations"

```python
from_to_pattern = r"\bfrom\s+[\w\s]+\s+to\s+[\w\s]+"
```

## Correlative Conjunction Overuse

AI over-relies on correlative pairs in close proximity:

| Pattern | Example |
|---------|---------|
| "whether...or" | "Whether you're a beginner or an expert" |
| "not only...but also" | "Not only does it improve X, but also Y" |
| "not just...but" | "Not just a tool, but a transformation" |

2+ correlative pairs in the same paragraph is a signal.

## Spatial Copula / Animated Inanimates

AI substitutes spatial or animate verbs for plain "is/are"
to inject false gravitas. The hallmark is a verb whose subject
is *inanimate* but the verb implies *agency or embodiment*. See
also `research-markers.md` Tier 5 for the word list.

Trigger verbs (flag when the subject is inanimate and the
verb is one of these):

```
lives in, lives at, sits at, sits between, sits within,
stands as, rests on, dwells in, exists at,
serves as, marks, represents, embodies, constitutes,
boasts, features, maintains, encompasses,
rooted in, anchored in, nestled in, situated at
```

Examples:

- "The skill **lives in** `plugins/scribe/`" (slop;
  the skill **is in** `plugins/scribe/`)
- "The cache **sits between** the API and database"
  (slop; the cache **is between**...)
- "The library **boasts** 50 features" (slop; the
  library **has** 50 features)
- "The framework **stands as a testament to** Y"
  (slop; delete or rewrite)

```bash
# Detect spatial copula verbs (exclude code blocks)
awk '/^```/{c=!c}!c' file.md | \
  grep -oP '\b(lives?|sits?|stands?|rests?|dwells?)\s+(in|at|on|between|within)\b' | \
  wc -l
```

| Count per 1000 words | Signal |
|----------------------|--------|
| 0 | Normal |
| 1-2 | Elevated; check subject animacy |
| 3+ | Strong AI signal |

### When to skip

- Subject is literally animate ("the developer lives in
  Berlin").
- Subject is a daemon, process, container, or service that
  has actual runtime presence ("the agent **runs** at
  `/var/run/...`", though prefer "runs" over "lives").
- Inside dialogue, quotations, or transcripts.
- Botanical/biological/etymological context ("the variant
  is rooted in Latin").

## Three-Fragment Burst

AI loves three short fragments in a row, usually adjectives
or verbs separated by periods. ContentBeta and the Stop-Slop
skill both name this directly.

Examples:

- "Focused. Aligned. Measurable."
- "Fast. Reliable. Cheap."
- "Built. Tested. Shipped."

```python
# Detect three single-word sentences in sequence
three_fragment = r"\b([A-Z][a-z]+)\.\s+([A-Z][a-z]+)\.\s+([A-Z][a-z]+)\."
```

| Count per 1000 words | Signal |
|----------------------|--------|
| 0-1 | Normal (legitimate punchy close) |
| 2+ | Strong AI signal; formulaic |

### When to skip

- The fragments are proper nouns or technical terms (e.g.,
  "Rust. Python. Go.").
- Inside a heading or chapter title.

## Sentence Length Clustering (Refined)

**Reddit citation data (2026) puts flat sentence rhythm
at 4.0% — the #2 most-cited human tell**, behind only
the em dash. It is also the most important regex-blind
tell: no keyword scanner can catch it. Readers describe
it as "the same cadence", "syntactic mad-lib",
"recognizable rhythm even without looking at the words."

The specific AI cluster is **15-25 words per sentence**.
Human writing ranges from 3-word fragments to 40+
word complex sentences. AI avoids both extremes.

```python
def length_clustering(sentences):
    lengths = [len(s.split()) for s in sentences]
    in_range = sum(1 for l in lengths if 15 <= l <= 25)
    return in_range / len(lengths)


# > 0.7 (70% of sentences in 15-25 range): strong AI signal
# > 0.85: very strong; only a deliberate style choice
#         would produce this in human writing
```

**Detection note:** rhythm uniformity and the 15-25
word cluster are complementary. A low `sentence_std_dev`
(see `## Sentence Length Uniformity` above) catches
uniform-but-short or uniform-but-long writing. The
cluster ratio catches the specific medium-sentence band
AI prefers. Run both.

**Prevention rule:** vary sentence length deliberately.
Let some sentences be 4-6 words. Let some run past 35
words when the logic requires it. The test: read it
aloud. If it sounds like a metronome, rewrite.

## Topic-Evidence-Summary Paragraph Template

AI paragraphs follow a rigid structure:
1. Topic sentence (states the point)
2. Supporting detail (1-3 sentences)
3. Summary/transition (restates or bridges)

Human writers vary this: some paragraphs are all evidence, some start with a question, some end abruptly.

Detection: check if the first and last sentences of each paragraph express the same idea using different words.

## Conclusion Mirroring

AI introductions and conclusions are near-paraphrases of each other. Check cosine similarity between first and last paragraphs.

Human writing ends with specifics, callbacks to earlier points, questions, or simply stops.

## Sycophancy / Position-Avoidance

**Reddit citation data (2026): 2.5% — the #4 tell.**
Auditors believe this is significantly under-ranked
because it is hard to isolate in a keyword pass.
One auditor found it rivals the em dash for citation
density within long posts about AI writing quality.

**Radar pattern (two behaviors, same root cause):**

1. **Sycophancy** — agrees, flatters, or hedges instead
   of taking a position. Opener-level: "Great question!",
   "You're absolutely right!", "Absolutely!". Body-level:
   qualifies every claim ("it depends", "it could be
   argued", "there are several approaches").

2. **Position-avoidance** — gives a menu instead of an
   answer. "On one hand X, on the other hand Y" without
   concluding. Listing every option when the user asked
   for a recommendation. Ending with "it's up to you"
   after presenting options.

Both behaviors trace to the same RLHF pressure: the
model is tuned toward agreement and safety, which
produces a voice that never commits. One Reddit commenter
quoted: *"Default Claude hedges everything. 'It depends
on your needs.' 'There are several approaches.'"*

**Detection (reader-level only; no regex can catch this):**

Ask these questions after reading a document:

- Does the author ever disagree with anything?
- Does the author give a direct answer, or a menu?
- When asked for a recommendation, does it arrive?
- Is the tone uniformly positive? No friction anywhere?
- Does every section end with a caveat or qualifier?

4+ "yes" answers = strong sycophancy signal.

**Boilerplate sycophancy phrases** (these ARE catchable):

```python
SYCOPHANCY_BOILERPLATE = [
    r"\bgreat question\b",
    r"\bexcellent question\b",
    r"\bthank you for (?:asking|raising|bringing)\b",
    r"\byou(?:'re| are) absolutely right\b",
    r"\bwould you like me to\b",
    r"\bI hope this helps\b",
    r"\bfeel free to ask\b",
    r"\blet me know if you (?:have|need)\b",
    r"\bplease (?:let me know|feel free)\b",
]
```

These are the lexical surface of a deeper pattern.
Their presence confirms sycophancy; their absence does
not rule it out. See also `identity-and-voice-leaks.md`
for the full boilerplate artifact list.

**Scoring:** in the structural score, 1+ boilerplate
phrases = +2. Reader-detected position-avoidance = +3
(flag in findings as `confidence: reader`).

## Fluent-but-Empty Prose

**Reddit citation data (2026): 0.7% — the #9 tell.**
Multiple auditors flag it as under-counted because it
is the hardest tell to isolate and the hardest to
articulate: *"AI writes word salad — beautiful looking
but has no nutritional value."* Another: *"No grammar
mistakes on essays that use elevated language but
ultimately say very little."*

**Root cause:** the model is optimized for fluency and
positive assessment, not for making claims. It produces
sentences that are grammatically correct, confident in
register, and contain no verifiable assertion.

**Detection test per paragraph:**

1. Identify the claim the paragraph makes.
2. Could you replace it with a single concrete fact,
   a number, or a named example?
3. If yes, the original paragraph is likely empty —
   the concrete version carries all the information.

**Pattern indicators (no regex; requires reading):**

- Every sentence is grammatically complete but none
  makes a falsifiable claim.
- Abstract nouns stack: "approach", "framework",
  "methodology", "strategy", "solution", "value."
- Sentences can be swapped between paragraphs without
  changing meaning.
- Removing a sentence does not change what the reader
  learns.
- The "word count" increases without the "information
  count" increasing.

**Prevention rule:** every paragraph must carry at
least one concrete item — a named example, a number,
a verifiable fact, or a specific decision. If it
cannot, delete it or compress it to one sentence.

**Scoring:** reader-detected; flag as `confidence:
reader`, add +2 to structural score per confirmed
empty paragraph (max 3 instances to cap at +6).
