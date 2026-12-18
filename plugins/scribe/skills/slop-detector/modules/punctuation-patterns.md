---
module: punctuation-patterns
category: detection
dependencies: [Bash, Grep]
estimated_tokens: 1700
---

# Punctuation Pattern Detection

Punctuation habits that mark generated prose: em dashes, arrow and
plus-sign connectors, smart quotes, colons, and semicolons. The
arrow, plus-sign, and smart-quote regexes are mirrored in
`data/languages/en.yaml` § `tier5`. The negation and contrast
family, the `, so` consequence tail, and the structural score are
in `structural-patterns.md`.

## Em Dash Analysis

AI uses em dashes (—) excessively as a rhetorical device. The
em-dash has become the most-cited single AI tell on Reddit,
HN, Wikipedia, and the Field Guide. Detection has two modes:
*audit* (forensic, applied to existing prose) and *prevention*
(applied to newly generated prose).

```bash
# Count em dashes per file
em_count=$(grep -o '—' "$file" | wc -l)
word_count=$(wc -w < "$file")
density=$((em_count * 1000 / word_count))
```

### Audit mode (existing prose)

| Density (per 1000 words) | Signal |
|--------------------------|--------|
| 0-1 | Normal |
| 2-4 | Elevated |
| 5-9 | High AI signal |
| 10+ | Very high AI signal |

### Prevention mode (newly generated prose)

**Target: zero em-dashes.** When the slop-detector runs on
docs that an agent just wrote (auto-invoked after `/doc-generate`,
`/doc-polish`, `/update-readme`, `/update-docs`, etc.), every
em-dash is a finding. Replace before write:

| Original em-dash use | Replacement |
|----------------------|-------------|
| Brief aside ("X — which is Y — does Z") | Commas: "X, which is Y, does Z" |
| Tangential info ("X — a Y — does Z") | Parentheses: "X (a Y) does Z" |
| Completed thought ("X. — Y") | Period: "X. Y." |
| Definition ("X — a tool that...") | Colon: "X: a tool that..." |
| Dramatic pause ("X — and that's why") | Rewrite without the pause |

The audit threshold is empirical (tolerant of human writers
who use em-dashes legitimately). The prevention threshold is
agent-applied and strict.

## ASCII Arrow Prose Connector

AI uses `->` and `→` as prose shorthand instead of writing
"to", "into", or "produces". Arrows are fine in code, type
signatures, and diagrams but mark AI-generated prose.

Examples:
- "spec -> plan -> tasks" (slop)
- "spec to plan to tasks" (human)
- "returns `int -> str`" (fine, code context)

```bash
# Detect arrows in prose (exclude code blocks)
awk '/^```/{c=!c}!c' file.md | grep -oP '\s->\s|→' | wc -l
```

## Plus-Sign Conjunction

AI uses `+` as a conjunction ("X + Y") in prose instead of
"and" or "with". This is a strong AI tell because human writers
almost never reach for `+` in prose. They have the word "and"
available. Fine in code, math, labels, version strings.

Examples:
- "hooks + skills" (slop)
- "hooks and skills" (human)
- "1 + 1 = 2" (fine, math)
- "Python 3.11+" (fine, version)
- "PostgreSQL + Redis stack" (slop in body prose; ok in a
  diagram label or stack-name tag)

```bash
# Detect prose plus signs (word + word pattern, exclude code)
awk '/^```/{c=!c}!c' file.md | grep -oP '\w\s\+\s\w' | wc -l
```

### Prevention rule

In newly generated prose, **every prose `+` is a finding.**
Replace `X + Y` with `X and Y`, `X with Y`, or restructure.

## Smart Quotes / Curly Quotation Marks

AI tools default to smart quotes (`"`, `"`, `'`, `'`)
because their copy-paste source was a word processor. In
plain-text docs, source code, and most markdown, prefer
straight quotes (`"`, `'`).

```bash
# Detect smart quotes outside code blocks
awk '/^```/{c=!c}!c' file.md | grep -oP '[“”‘’]' | wc -l
```

| Count per 1000 words | Signal |
|----------------------|--------|
| 0 | Normal for technical docs |
| 1-2 | Elevated (probable AI paste) |
| 3+ | Strong AI signal |

### When to skip

- The project is fiction or long-form publishing where smart
  quotes are house style.
- The match is inside a quoted excerpt from a published source.

## Colon Addiction

AI uses colons to introduce explanations at 3-5x the human rate.

Pattern: "Topic: explanation" as a sentence structure.

```bash
# Count colons used as sentence-internal punctuation
grep -oP '(?<=[a-z]): (?=[A-Z])' file.md | wc -l
```

Combined with em dash overuse, this creates a "punctuation for professionalism" signature.

## Semicolon Avoidance

AI rarely uses semicolons. The ratio of em dashes to semicolons is skewed compared to human writing, where semicolons appear in roughly 1 in 50 sentences for experienced writers.

```bash
em_dashes=$(grep -o '—' file.md | wc -l)
semicolons=$(grep -o ';' file.md | wc -l)
# Human ratio: roughly equal. AI ratio: 10:1 or worse.
```

The avoidance heuristic is about a *missing* semicolon where a
human would use one. It is not a license to add them. The
opposite failure, below, is now the more common one.

## Semicolon Splice

Newer models reach for the semicolon as a sophistication
marker, splicing two independent clauses where a period or a
coordinating conjunction reads more naturally. The clause after
the semicolon could stand alone as its own sentence, and almost
always reads better that way. Use a semicolon in prose only
when it is absolutely necessary: a list whose items already
carry internal commas is the one durable case. The runtime
pattern (`tier5.semicolon_splice`, high confidence since
2026-09-18) matches only the splice: no comma on either side of
the semicolon and a lowercase continuation to a sentence end, so
the list case is not reported at all, and a reference such as
"; See Table 2" is left alone.

Examples:

- "The system is fast; it handles a million requests." (slop;
  split into two sentences, or join with "and")
- "Run the tests; they validate the change." (slop; "Run the
  tests. They validate the change.")
- "The cache holds three tiers: hot, in memory; warm, on
  local disk; and cold, in object storage." (fine; the items
  carry internal commas, so the semicolons disambiguate)

Rephrase, in order of preference:

1. Split into two sentences (period). Default choice.
2. Join with "and" or "but" when the clauses are tightly
   linked. Do not trade the semicolon for a ", so" tail (next
   section).
3. Keep the semicolon only when removing it creates ambiguity
   (a list with internal commas).

```bash
# Detect prose semicolons (word ; word). The awk pass strips
# fenced code; the sed pass strips inline code (`x;`) and URLs,
# so a backticked `arr.push();` never counts. This mirrors the
# spelling normalizer's protected spans (fenced + inline + URL).
# Confidence is low: every remaining hit is surfaced for human
# judgment, not auto-rewritten. A list with internal commas is
# a keep.
awk '/^```/{c=!c}!c' file.md \
  | sed -E 's/`[^`]*`//g; s#https?://[^ ]*##g' \
  | grep -oP '\w;\s+\w' | wc -l
```
