# Step Cost

StepCost is an observable cost proxy that increases as budget depletes.
It is not a direct measurement of tokens or latency, but a lightweight
control signal used to discount Gain estimates.

## Formula

`StepCost(a | s_t) -> [0, 1]`

```
StepCost(a | s_t) = min(1.0, w1 * step_ratio
                           + w2 * token_ratio
                           + w3 * model_cost_ratio
                           + coordination_overhead)
```

The cap keeps StepCost on the same [0, 1] scale as Gain, Uncertainty
and Redundancy, which is what the stated utility range in `SKILL.md`
assumes. Without it, dispatch overhead (up to +0.3) and a token_ratio
above 1 push StepCost past 1.

## Component Definitions

**step_ratio** = `current_step / max_steps` (budget burn rate)

**token_ratio** = `estimated_action_tokens / token_ceiling`

Set to 0 when no ceiling is configured, and weights renormalize in that
case (see Null Token Ceiling below).

**model_cost_ratio**

| Tier     | Claude example | Ratio |
|----------|----------------|-------|
| small    | haiku          | 0.06  |
| mid      | sonnet         | 0.25  |
| large    | opus           | 0.5   |
| frontier | fable          | 1.0   |

Each ratio is the tier's input list price divided by the most expensive
tier's, so the term stays in [0, 1] like the other two. Compute the
column from your provider's price list. The ratios above use Claude
models at their 2026-12 prices ([pricing]): Fable 5.2 $8, Opus 5.5 $4,
Sonnet 5.5 $2 and Haiku 5.5 $0.50 per MTok. Haiku 5.5 charges $0.10
below 100k prompt tokens and $0.50 above, and the ratio uses the higher
rate so the cost is never understated.

When a model release moves these prices, recompute the column from the
pricing page rather than scaling the old values.

External models via `conjure` use delegation-core's own cost
estimation.

[pricing]: https://platform.claude.com/docs/en/about-claude/pricing

## Weight Defaults

| Weight | Default | Null-ceiling renorm |
|--------|---------|---------------------|
| w1     | 0.5     | 0.71                |
| w2     | 0.3     | 0.00                |
| w3     | 0.2     | 0.29                |

## Null Token Ceiling

When `token_ceiling` is null, `token_ratio = 0` and the w2 term drops
out entirely.
Weights renormalize to w1 = 0.71, w3 = 0.29.

## Dispatch-Scope Overhead

For actions in dispatch scope, add a `coordination_overhead` term
(inside the cap above) derived from Brooks's Law:

| Agent count | Overhead |
|-------------|----------|
| 1-3         | +0.0     |
| 4-5         | +0.1     |
| 6-8         | +0.2     |
| 9+          | +0.3     |

## Worked Example

Step 3 of 10, large tier, no token ceiling:

```
StepCost = 0.71 * (3/10) + 0.29 * 0.5
         = 0.71 * 0.3 + 0.145
         = 0.213 + 0.145
         = 0.358
```

## Design Note

Cost increases as budget depletes: early actions are cheap, late
actions are expensive.
This produces the diminishing-returns curve from the paper's Fig. 4.
