---
name: ideate
description: Generate diverse solution candidates with category-spanning ideation methods and rotation. Use when stuck on a design or fighting repetitive LLM output.
category: research
tags:
  - ideation
  - creativity
  - diversity
  - mode-collapse
  - problem-solving
estimated_tokens: 500
progressive_loading: true
modules:
  - modules/evidence.md
---

# Ideation: Diverse Methods With Rotation

**Diversity comes from selecting different methods.**

Generating ten ideas from one mental frame yields ten variations
of the same idea. The fix is to ideate from different categories of
method, then rotate methods across passes so the next round does not
repeat the last. This is the documented lever against LLM mode
collapse.

## When NOT To Use

- Surveying what already exists (use `tome:research`)
- Cross-domain analogies specifically (use `tome:triz`)

## The one design rule

Structure the reasoning, not the output.

"The Price of Format" (arXiv 2505.18949) found that rigid output
templates collapse output diversity, while reasoning scaffolds raise
it. So each method hands you a reasoning prompt. Do not force the
ideas into a fixed schema while generating. Impose structure only when
reporting the final set.

## Catalog

Nine curated methods across seven categories, each with a conservative
evidence grade. `select` prints the grade with each method. Load
`modules/evidence.md` for the full table, the evidence behind each
grade, and the sources, when you cite a grade or weigh one method
against another.
For the structured analogical form, use `Skill(tome:triz)`.

## Workflow

Each step that needs the catalogue is one command, and each prints
JSON. The catalogue is YAML, so each runs through `uv` with PyYAML and
the plugin source on the path.

1. Pick how many approaches you want (3 to 5 is the useful range).
2. Select methods spanning distinct categories. The output carries each
   method's category, evidence grade, and reasoning prompt:

   ```bash
   PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src" uv run --no-project --with pyyaml python -m tome.channels.ideation select --n 4
   ```

3. Apply each method's `prompt` to the problem. Generate ideas freely.
   Do not normalize them into a schema yet.
4. On a second pass, rotate so no method repeats until the catalog is
   exhausted. Exclude the ids already used, or plan every pass up front:

   ```bash
   PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src" uv run --no-project --with pyyaml python -m tome.channels.ideation select --n 4 --exclude scamper,inversion
   PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src" uv run --no-project --with pyyaml python -m tome.channels.ideation plan --passes 3 --n 3
   ```

5. Score each candidate from 0 to 10 per criterion, then weight it:

   ```bash
   PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src" uv run --no-project --with pyyaml python -m tome.channels.ideation score --scores '{"novelty": 8, "fit": 7, "feasibility": 6, "simplicity": 7, "reversibility": 5, "impact": 6}'
   ```

6. Report the final set with rationale and scores.

## Scoring

The weights are novelty 0.25, fit 0.20, feasibility 0.20, simplicity
0.15, reversibility 0.10, and impact 0.10, per
`Skill(leyline:evaluation-framework)`. A novelty score of 8 or higher
without evidence is capped to 7. Add `--novelty-evidence` only when you
have checked for prior art and found the idea new. A criterion name the
weights do not list is refused, because a missing criterion scores 0.

## Anti-goals

- Do not generate many ideas from one method and call it diverse.
- Do not impose a rigid output schema during generation. It collapses
  diversity.
- Do not present anecdotal-evidence methods as proven. Cite the grade.
- Do not import the full 20-method bundle. The catalog is curated on
  purpose.

## Exit Criteria

- [ ] At least 3 candidate approaches were generated, each from a
      method in a distinct category (verifiable: the `select` output
      used spans `>= 3` distinct `category` values).
- [ ] A second pass, if run, used `select --exclude` or `plan` so no
      method repeated before the catalog was exhausted.
- [ ] Each candidate carries a `weighted_total` from `score`, with
      any uncapped novelty backed by an explicit prior-art check.
- [ ] Only the final report structures the output.
