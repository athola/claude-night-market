# Superpowers benchmark re-verification

`analyze.py` recomputes Randal Olson's December 2026 benchmark of the
Superpowers skill plugin from his published per-run scores, and adds the
uncertainty his write-up leaves out. Run it with `python3 analyze.py`.

The data is `data/scores.csv` from [rhiever/superpowers-benchmark][repo] at
commit `1cc0a573e4700533eeca04646363320146aaa9bd`, copied unchanged under
its MIT license (`data/LICENSE`). Olson's write-up is [here][post].

## What it shows

| Model | Without | With | Delta | 95% CI | Better / worse / tied | Sign p | Holm p |
|-------|---------|------|-------|--------|-----------------------|--------|--------|
| GPT-6.2 Sol | 65.5% | 54.8% | -10.7pp | -19.0 to -3.4 | 1 / 8 / 33 | 0.039 | 0.117 |
| GPT-6.1 Terra | 56.0% | 53.6% | -2.4pp | -11.6 to +6.9 | 3 / 4 / 35 | 1.000 | 1.000 |
| GPT-6 Luna | 27.4% | 34.5% | +7.1pp | -5.6 to +19.4 | 8 / 5 / 29 | 0.581 | 1.000 |

The point estimates match the post exactly. Only Sol's drop excludes zero,
and it does not survive a Holm correction across the three models. Luna's
gain is inside the noise. The benchmark ran Codex CLI with GPT models, so it
measures nothing about Claude Code directly.

Three properties of the data bound how far it can be read:

- Of 72 runs per model and workflow, 30 to 56 carry no cost record. The
  cost medians rest on 40 to 42 runs per arm, but 16 for Luna with skills.
- Two draws of the same issue and workflow disagree on 12% to 18% of issues,
  so one draw per issue is noisy.
- At the observed spread, detecting a 5-point paired difference at 80% power
  needs roughly 245 to 510 issues. The benchmark has 42.

The interval is a paired bootstrap that resamples whole repositories (10,000
resamples, seed 147), the scheme Olson's `methods.md` describes.
`tests/test_superpowers_replication.py` pins every number above.

[repo]: https://github.com/rhiever/superpowers-benchmark
[post]: https://www.randalolson.com/2026/12/12/superpowers-plugin-coding-agent/
