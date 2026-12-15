---
name: evaluation-framework
description: Weighted scoring, thresholds, and agent-action utility by gain and cost. Use for quality gates or deciding whether a step, tool call, or dispatch is worth it.
alwaysApply: false
category: infrastructure
tags:
- evaluation
- scoring
- decision-making
- metrics
- quality
dependencies: []
provides:
  infrastructure:
  - weighted-scoring
  - threshold-decisions
  - evaluation-patterns
  patterns:
  - criteria-definition
  - scoring-methodology
  - decision-logic
usage_patterns:
- quality-evaluation
- scoring-systems
- decision-frameworks
- rubric-design
complexity: beginner
estimated_tokens: 550
progressive_loading: true
modules:
- modules/multi-metric-evaluation-methodology.md
- modules/utility.md
- modules/state-builder.md
- modules/gain.md
- modules/step-cost.md
- modules/uncertainty.md
- modules/redundancy.md
- modules/action-selector.md
- modules/integration.md
---

# Evaluation Framework

## Overview

The shared shape for scoring an artifact and acting on the score:
criteria with weights, a 0-100 score per criterion, a weighted total,
and thresholds mapped to actions. Plugins that gate on a score
declare `dependencies: [leyline:evaluation-framework]` and supply
their own criteria. The second half of the skill, `modules/utility.md`,
applies the same weighting to a different question: whether an agent
action is worth its cost.

## When To Use

- Designing a quality gate or review rubric that ends in an action
- Deciding whether a tool call, agent dispatch, or another iteration
  is worth its cost (load `modules/utility.md`)

## When NOT To Use

- Pass/fail checks with nothing to weigh

## Core Pattern

### 1. Define Criteria

```yaml
criteria:
  correctness: {weight: 0.40, description: Does it work as intended?}
  maintainability: {weight: 0.25, description: Can the next reader change it?}
  performance: {weight: 0.20, description: Does it meet its budget?}
  testing: {weight: 0.15, description: Do tests fail when it breaks?}
```

Weights sum to 1.0. Write the sum down next to the weights, because a
set that silently sums to 1.10 overweights every criterion.

### 2. Score Each Criterion

Score 0-100 against a written anchor for each band, so two reviewers
reading the same artifact land in the same band.

### 3. Calculate Weighted Total

```python
total = sum(scores[c] * weights[c] for c in weights)
# (85 * 0.40) + (92 * 0.25) + (78 * 0.20) + (70 * 0.15) = 83.1
```

**Verification:** check that the weights sum to 1.0
(`assert abs(sum(weights.values()) - 1.0) < 1e-9`) before applying a
threshold. Weights that do not sum to 1.0 put the total off the 0-100 scale
the thresholds assume.

### 4. Apply Decision Thresholds

```yaml
thresholds:
  85-100: Approve
  70-84: Approve with feedback
  50-69: Request changes
  0-49: Reject
```

A score that gates a decision becomes the target. Agent output drifts
from a visible proxy as the work grows, and standard maintainability
metrics explain little of why agent code is harder to extend
(`docs/knowledge-corpus/decoherence.md`). Pair each gating score with
one check the score does not include: a held-out test, a run on real
input, or a reviewer reading the output.

## Quick Start

1. List the criteria that would change the decision, and drop the rest
2. Weight them and write the sum beside the weights
3. Write one anchor per score band for each criterion
4. Map every threshold band to an action, since a band that triggers
   nothing invites scoring by feel
5. Name the outside check for each gating score

## Modules

- Load `modules/utility.md` when deciding whether to dispatch an
  agent, make a tool call, or stop. It scores each action as gain
  minus weighted cost, uncertainty, and redundancy, and links its
  component modules: `modules/state-builder.md`, `modules/gain.md`,
  `modules/step-cost.md`, `modules/uncertainty.md`,
  `modules/redundancy.md`, `modules/action-selector.md`, and
  `modules/integration.md`
- Load `modules/multi-metric-evaluation-methodology.md` when a
  weighted sum is the wrong rule: one metric must veto, the order is
  strict, or no metric may trade against another

## Exit Criteria

- [ ] Criteria defined, with weights whose written sum is 1.0
- [ ] Each criterion has an anchor for every score band
- [ ] Every threshold band maps to a named action
- [ ] Each gating score names its check outside the score
- [ ] A utility decision cites the `modules/utility.md` terms it used
