---
name: voice-extract-playbook
description: Extracts a user's writing voice from text samples via SICO comparative analysis. Use when building a voice profile for consistent generation.
globs: "**/*.{md,txt}"
alwaysApply: false
category: writing-quality
tags:
- voice
- extraction
- sico
- style-transfer
- writing
tools: []
complexity: high
estimated_tokens: 3200
progressive_loading: true
modules:
- modules/sico-extraction.md
- modules/sample-intake.md
- modules/register-creation.md
- modules/research-basis.md
dependencies:
- scribe:style-learner
- scribe:slop-detector
---

# Voice Extraction Skill

Extract a user's writing voice through SICO comparative analysis.

## When NOT To Use

- Writing text in a profile that already exists (use
  `scribe:voice-generate`)
- Refining a profile from edits (use `scribe:voice-learn`)

## Method: Comparative Feature Extraction

Rather than measuring surface metrics, this skill uses SICO
Phase 1: feed the model user writing samples alongside its own
default output on the same topics. The model describes what the
user does differently. This produces voice descriptions that
encode implicit structural patterns no metrics can capture.

The papers and reports behind these choices, and what each one
changed in the extraction passes, are in `modules/research-basis.md`.
Read it before changing what the passes ask for.

## Key Principles (from research)

1. **Anonymize samples**: Label as "Sample 1", "Sample 2", etc.
   Context labels cause the extractor to anchor on content
   rather than reading a unified voice.

2. **Variety over volume**: 10 samples across different topics
   beats 20 on the same subject. The extraction needs to see
   what stays constant when everything else changes.

3. **Casual writing is distinctive**: Reddit comments, slack
   messages, quick emails. Polished pieces have rough edges
   edited away, and those edges are where voice lives.

4. **Pressure test for specificity**: If extraction output
   sounds generic ("uses varied sentence lengths"), run pass 2
   and force specificity. Good output reads like followable
   instructions.

5. **Use the strongest reasoning model available for extraction**
   (Opus or larger on Claude), and report which model ran. It gives
   finer-grained feature descriptions, especially for registers
   where subtle tonal shifts matter. When this session runs Sonnet or Haiku, run
   Steps 2-4 as one dispatch:

   ```
   Agent(general-purpose):
     - model: opus
     - prompt: {Steps 2-4 of this skill, and $PROFILE_DIR/samples}
   ```

   The subagent writes the baselines too, because Text B must be
   the extracting model's own default. It sees nothing from this
   conversation and reads the samples from disk. Sample intake
   and the user's confirmation stay in this session. On an Opus
   or Fable session, run the steps inline.

## Required Progress Items

1. `voice-extract:samples-collected` - Writing samples gathered
2. `voice-extract:samples-anonymized` - Labels stripped, numbered
3. `voice-extract:baseline-generated` - The model's default output on same topics
4. `voice-extract:extraction-pass-1` - Broad comparative features
5. `voice-extract:extraction-pass-2` - Pressure test for specificity
6. `voice-extract:profile-written` - extraction.md created

## Step 1: Sample Intake

Load: `@modules/sample-intake`

### Directory Mode

```bash
# Scan for samples
PROFILE_DIR="$HOME/.claude/voice-profiles/{name}"
mkdir -p "$PROFILE_DIR/samples"

# Copy samples from user-provided directory
# Rename to Sample-01.md, Sample-02.md, etc.
```

### Interactive Mode

Present the user with:
```
Paste your writing sample below (minimum 200 words).
Type END on a new line when done.
```

Repeat until user says "done collecting" or reaches 10+ samples.

### Manifest

Create `manifest.json`:
```json
{
  "profile_name": "{name}",
  "created": "YYYY-MM-DD",
  "samples": [
    {
      "id": "sample-01",
      "original_source": "anonymized",
      "word_count": 450,
      "date_added": "YYYY-MM-DD"
    }
  ],
  "extraction_model": "opus",
  "extraction_date": null,
  "registers": ["default"]
}
```

### Validation

- Minimum 3 samples
- Minimum 500 words total
- Each sample minimum 100 words
- Variety check: warn if all samples share obvious topic

### Interview: what to keep, what to avoid

Samples show what the writer does. Ask what they never do and what
they want kept, because a linter will flag some of their real habits:

1. Which words, phrases or constructions do you never use? These
   go to `banned-phrases.md`, applied to drafts after generation.
2. Which of your habits should survive a cleanup pass, even where a
   slop check flags them (first person, very short paragraphs, a
   dash you do use)? These go to `preserve.md`.
3. What do these samples have in common that your other writing
   does not (venue, reader, formality)?

Ask the third because imitation from samples holds up in structured
genres such as news and email and falls off in informal blogs and
forums (arXiv 2509.14543). Note the genre in the manifest.

## Step 2: Baseline Generation

For each sample's topic/context, generate the model's default
output on the same subject. This creates the comparison pair.

**Prompt for baseline**:
```
Write a short piece about [topic extracted from sample].
Use your natural default style. Do not try to match any
particular voice or style. Just write naturally about this
subject in approximately [word_count] words.
```

Store baselines alongside samples for comparison.

## Step 3: SICO Extraction Pass 1

Load: `@modules/sico-extraction`

The core comparative prompt:

```
I'm going to show you pairs of text. In each pair:
- Text A is written by a specific person
- Text B is your default output on the same topic

Your task: describe what the writer of Text A does
differently from your default style. Focus on:

- Structural patterns (paragraph shapes, section architecture)
- Rhetorical moves (how they build arguments, make transitions)
- Tonal devices (hedging patterns, commitment patterns)
- Sentence-level techniques (clause structure, rhythm)
- Vocabulary tendencies (physical vs abstract language,
  technical vs conversational)
- Distinctive habits (parentheticals, fragments, questions)

Do NOT describe surface metrics (average sentence length,
word count). Describe the voice in terms a writer could
follow. Be specific enough that someone could use your
description to imitate this voice.

[Pairs follow]
```

### Quality Gate

If the extraction output contains any of these generic phrases,
reject and re-run with higher specificity demand:

- "uses varied sentence lengths"
- "maintains a conversational tone"
- "balances formal and informal"
- "engages the reader"
- "creates a sense of"

## Step 4: Extraction Pass 2 (Pressure Test)

```
Review your feature description. For each characteristic
you identified, answer:

1. Could this describe 50% of writers? If yes, be more
   specific or remove it.
2. Can someone follow this as a concrete instruction?
   If not, add an example from the samples.
3. Are there patterns you noticed but didn't name?
   Writers often have unnamed habits. Look for:
   - How they use parentheticals
   - Where they commit vs hedge
   - Physical language for abstract concepts
   - Rhythm of building caution then dropping unhedged claims
   - How they anticipate reader objections

Revise your description to be more specific and followable.
```

## Step 5: Write Profile

Write the extraction to `~/.claude/voice-profiles/{name}/extraction.md`:

```markdown
# Voice Extraction: {name}

## Feature Description

[SICO extraction output here]

## Craft Rules (Detection-Neutral)

These techniques improve writing without increasing
AI detectability:

- Concrete-first: Lead with specific, physical details
- Naming: Label patterns and dynamics explicitly
- Opening moves: Start mid-thought or with a specific moment
- Human-moment anchoring: Ground abstractions in lived experience
- Aphoristic destinations: Write sentences worth repeating alone

## Exemplars

[3-5 excerpts of 100-200 words from the samples, chosen for range.
Few-shot excerpts matched the author's style up to 23.5x more often
than zero-shot prompting (arXiv 2509.24930), and voice-generate puts
these in the generation prompt]


## Notes

- Extraction model: {model}
- Extraction date: {date}
- Sample count: {n}
- Total word count: {words}
```

Write the interview's two lists as their own files beside it, never
into `extraction.md`, which voice-generate pastes whole into the
generation prompt:

- `banned-phrases.md`: the standard AI vocabulary list plus the
  writer's additions, applied to drafts after generation
- `preserve.md`: the habits a cleanup pass leaves alone

Create default register at `registers/default.md` from the
extraction output.

## Exit Criteria

- [ ] Profile directory exists with manifest
- [ ] extraction.md contains specific, followable voice description
- [ ] Default register created
- [ ] No generic phrases in extraction output
- [ ] User has reviewed and confirmed the extraction captures
  their voice
