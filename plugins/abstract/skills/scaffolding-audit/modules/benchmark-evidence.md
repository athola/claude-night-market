---
name: benchmark-evidence
description: The bar a skill benchmark must clear before it supports keeping or cutting skills
category: skill-management
---

# Benchmark Evidence

A benchmark that turns skills on and off measures one harness, one model
and one skill set. Read its claim no wider than that, and only as far as
its uncertainty allows.

## The bar

Check each before citing a result for or against a skill:

| Check | Why it matters |
|-------|----------------|
| Harness and model match yours | A result on another agent or model family transfers by assumption only |
| Paired by task | Arms compared on different tasks confound skill with task difficulty |
| Interval clusters by repository | Tasks from one repository move together, which narrows a per-task interval falsely |
| Correction across models or arms | Several comparisons at p < 0.05 produce a false positive by chance |
| Draw-to-draw disagreement reported | Two runs of one arm on one task often disagree, which makes one draw per task noisy |
| Missing cost rows counted | A cost median over a minority of runs describes that minority |
| Power stated | A null result from too few tasks says nothing about a small effect |
| "No harm" tested as non-inferiority | A non-significant difference is not evidence of equivalence |

## Worked example: the Superpowers benchmark

Randal Olson ran 42 issues with and without the Superpowers skill plugin
([post][olson], data at [rhiever/superpowers-benchmark][repo], commit
`1cc0a573e4700533eeca04646363320146aaa9bd`). The night-market repository
recomputes it from the published `scores.csv` in
`benchmarks/superpowers_replication/`, and
`tests/test_superpowers_replication.py` pins every number. Run it there:

```bash
python3 benchmarks/superpowers_replication/analyze.py
```

What it shows, against the bar:

- It ran Codex CLI with GPT models. It measures nothing about Claude
  Code directly.
- Only one model's drop excludes zero on a repository-clustered
  interval, and that drop does not survive Holm across the three models.
  The other two deltas, one of them a gain, are inside the noise.
- Two draws of the same arm disagree on 12% to 18% of issues, and most
  cost rows are missing for some arms.
- Detecting a 5-point paired difference at 80% power needs roughly 245
  to 510 issues. The benchmark has 42.

So it supports "skills add runtime", since median runtime rose for all
three models, and supports neither a cost claim nor "skills lower
success". `benchmarks/live_ab/PREREG.md` preregisters the run that could:
paired tasks on SWE-bench-Live, three draws per task, a
repository-clustered bootstrap, Holm across hypotheses, and a one-sided
non-inferiority test at a 3-point margin (5 if the budget forces it).
Until it runs, no outcome claim is made for or against the skills this
repository ships.

## What the literature adds

| Source | Finding |
|--------|---------|
| [arXiv 2602.11988][ctx] | Context files rarely raise task success and add over 20% inference cost |
| [arXiv 2611.13709][adh] | Instructions split into always-followed and never-respected. Most can become measurement scripts |
| [arXiv 2601.20404][agents] | An AGENTS.md cut runtime 28.6% and output tokens 16.6%: the counter-evidence |
| [arXiv 2603.15401][swe-skills] | 92 of 98 skills had no significant effect, and single skills ranged +17.7 to -17.0 points |
| [arXiv 2411.00640][miller] | K draws per task cut variance by (1+2/K)/3 in Miller's model |

The SWE-Skills-Bench spread is why a blanket on/off test is the wrong
unit. Attribute per skill family with knockout arms, and keep the
families that survive.

[olson]: https://www.randalolson.com/2026/12/12/superpowers-plugin-coding-agent/
[repo]: https://github.com/rhiever/superpowers-benchmark
[ctx]: https://arxiv.org/abs/2602.11988
[adh]: https://arxiv.org/abs/2611.13709
[agents]: https://arxiv.org/abs/2601.20404
[swe-skills]: https://arxiv.org/abs/2603.15401
[miller]: https://arxiv.org/abs/2411.00640
