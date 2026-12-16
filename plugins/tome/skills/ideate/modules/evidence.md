# Ideation Method Evidence

The catalog table and the sources behind its grades, for
`Skill(tome:ideate)`. `methods.yaml` in `tome.channels.ideation_data`
is the source of truth, and a test holds this table to it.

## Catalog

Nine methods that port to technical problem-solving, each tagged with
an honest evidence grade (see Sources below):

| Method | Category | Evidence |
|--------|----------|----------|
| SCAMPER | transformation | weak |
| SIT task unification | transformation | mixed |
| Morphological analysis (Zwicky) | decomposition | mixed |
| SIT subtraction | decomposition | mixed |
| Cross-domain analogy (TRIZ, Synectics) | analogical | mixed |
| Inversion (reverse brainstorming, pre-mortem) | inversion | anecdotal |
| Constraint provocation | perturbation | anecdotal |
| Devil's advocacy | adversarial | mixed |
| Multiple working hypotheses | hypothesis | mixed |

The grades are deliberately conservative. Individual-method evidence
is thin. The value is in the diverse-selection-plus-rotation pattern.
For finding an implied-but-empty cell in a
concept space, map the field and its hidden optimization axis first,
then apply generation methods to fill the gap.

## Sources

The diversity rationale and method evidence grades draw on:

- Verbalized Sampling (arXiv 2510.01171): distributional prompting for
  1.6 to 2.1x diversity gains, training-free.
- The Price of Format (arXiv 2505.18949): rigid output schemas collapse
  generation diversity. This is the basis for the
  reasoning-prompt-not-schema rule in the skill.
- Barriers to Diversity in LLM-Generated Ideas (arXiv 2602.20408):
  chain-of-thought reduces fixation, and diverse personas restore collective
  diversity.
- The originality and SCAMPER / morphological-analysis education
  literature is the basis for the per-method evidence grades.
- Innovation Paradox (Shi et al., Design Science 2024): patent
  analysis of 4M+ concepts found originality declined 31% from
  1981-2016 as concept space expanded. Cognitive burden drives
  clustering near familiar terrain rather than the edge.
- Devil's advocacy: Schwenk, OBHDP 47(1), 1990, a meta-analysis in
  which devil's advocacy beat the expert-plan approach. Graded mixed
  because one model arguing both sides is weaker than two people.
- Multiple working hypotheses: Lord, Lepper and Preston, JPSP 47(6),
  1984, where considering the opposite corrected biased judgment. The
  prompt stays light on purpose: in Dhami, Belton and Mandel, Applied
  Cognitive Psychology 33(6), 2019, the full hypothesis matrix (ACH)
  did not improve analyst accuracy.

Methods surveyed and not catalogued, with grades, are in ADR-0024.
