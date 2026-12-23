"""Re-verify Randal Olson's Superpowers benchmark from its published scores.

The data is ``data/scores.csv`` from rhiever/superpowers-benchmark at commit
1cc0a573e4700533eeca04646363320146aaa9bd (MIT, see ``data/LICENSE``). Each
row is one scored run: a task, a model, a draw (``original`` or ``repeat``),
a workflow (``plain`` is Codex alone, ``settled`` is Codex with the patched
Superpowers skill set), whether it solved the task, its wall-clock seconds,
and its estimated credits when those were recorded.

Olson's blog reports point estimates only. This module adds what a reader
needs to judge them: a repository-clustered paired bootstrap interval per
model, an exact sign test on issues where the arms disagree, a Holm
correction across the three models, a cohort split, the share of runs with
no cost record, how often two draws of one arm disagree, and the number of
issues a paired comparison would need for 80% power.

Stdlib only, so it runs on the Python that ships with macOS.
"""

from __future__ import annotations

import csv
import math
import random
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

SCORES = Path(__file__).parent / "data" / "scores.csv"
PLAIN = "plain"
SKILLS = "settled"
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 147
Z_ALPHA = 1.96  # two-sided 0.05
Z_POWER = 0.8416  # 80% power


@dataclass(frozen=True)
class ModelResult:
    """Paired comparison of the two workflows for one model."""

    model: str
    issues: int
    plain_rate: float
    skills_rate: float
    delta: float
    ci_low: float
    ci_high: float
    better: int
    worse: int
    tied: int
    sign_p: float
    diff_sd: float


def load(path: Path = SCORES) -> list[dict[str, str]]:
    """Read the scored runs."""
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def _per_issue_means(
    rows: list[dict[str, str]], model: str
) -> list[tuple[str, float, float]]:
    """Return (repository, plain mean, skills mean) per issue.

    Draws of the same issue, model and workflow are averaged first, so an
    issue with two draws and one with one draw count once each, which is
    how Olson pools them.
    """
    runs: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    for row in rows:
        if row["model"] == model:
            key = (row["benchmark"], row["task_id"], row["workflow"])
            runs[key].append(int(row["solved"]))
    issues = sorted({(bench, task) for bench, task, _ in runs})
    paired = []
    for bench, task in issues:
        plain = runs[(bench, task, PLAIN)]
        skills = runs[(bench, task, SKILLS)]
        repository = task.split("__")[0]
        paired.append((repository, statistics.mean(plain), statistics.mean(skills)))
    return paired


def exact_sign_test(better: int, worse: int) -> float:
    """Two-sided exact binomial test on the issues where the arms differ."""
    n = better + worse
    if n == 0:
        return 1.0
    k = min(better, worse)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def clustered_bootstrap(
    diffs: list[float],
    clusters: list[str],
    seed: int = BOOTSTRAP_SEED,
    level: float = 0.95,
) -> tuple[float, float]:
    """Two-sided interval for the mean difference, resampling whole repositories."""
    groups: dict[str, list[float]] = defaultdict(list)
    for diff, cluster in zip(diffs, clusters):
        groups[cluster].append(diff)
    names = sorted(groups)
    rng = random.Random(seed)
    means = []
    for _ in range(BOOTSTRAP_RESAMPLES):
        sample = [d for _ in names for d in groups[rng.choice(names)]]
        means.append(statistics.mean(sample))
    means.sort()
    tail = (1 - level) / 2
    low = means[round(tail * BOOTSTRAP_RESAMPLES) - 1]
    high = means[round((1 - tail) * BOOTSTRAP_RESAMPLES) - 1]
    return low, high


def compare(rows: list[dict[str, str]], model: str) -> ModelResult:
    """Paired comparison of the plain and skills workflows for one model."""
    paired = _per_issue_means(rows, model)
    diffs = [skills - plain for _, plain, skills in paired]
    low, high = clustered_bootstrap(diffs, [repo for repo, _, _ in paired])
    better = sum(d > 0 for d in diffs)
    worse = sum(d < 0 for d in diffs)
    return ModelResult(
        model=model,
        issues=len(paired),
        plain_rate=statistics.mean(p for _, p, _ in paired),
        skills_rate=statistics.mean(s for _, _, s in paired),
        delta=statistics.mean(diffs),
        ci_low=low,
        ci_high=high,
        better=better,
        worse=worse,
        tied=len(diffs) - better - worse,
        sign_p=exact_sign_test(better, worse),
        diff_sd=statistics.pstdev(diffs),
    )


def holm(p_values: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values, monotone and capped at 1."""
    ordered = sorted(p_values.items(), key=lambda item: item[1])
    adjusted: dict[str, float] = {}
    running = 0.0
    total = len(ordered)
    for rank, (name, p) in enumerate(ordered):
        running = max(running, min(1.0, (total - rank) * p))
        adjusted[name] = running
    return adjusted


def issues_for_power(diff_sd: float, effect: float) -> int:
    """Issues needed to detect ``effect`` at 80% power, alpha 0.05, paired."""
    return math.ceil(((Z_ALPHA + Z_POWER) * diff_sd / abs(effect)) ** 2)


def missing_cost(rows: list[dict[str, str]]) -> dict[tuple[str, str], int]:
    """Runs per (model, workflow) with no recorded cost estimate."""
    missing: dict[tuple[str, str], int] = defaultdict(int)
    for row in rows:
        if not row["estimated_credits"]:
            missing[(row["model"], row["workflow"])] += 1
    return dict(missing)


def draw_disagreement(rows: list[dict[str, str]]) -> dict[str, float]:
    """Share of two-draw issues whose draws disagree, per workflow."""
    draws: dict[tuple[str, str, str], dict[str, int]] = defaultdict(dict)
    for row in rows:
        key = (row["model"], row["task_id"], row["workflow"])
        draws[key][row["draw"]] = int(row["solved"])
    flips: dict[str, list[bool]] = defaultdict(list)
    for (_, _, workflow), pair in draws.items():
        if len(pair) == 2:
            flips[workflow].append(pair["original"] != pair["repeat"])
    return {workflow: sum(v) / len(v) for workflow, v in flips.items()}


def models(rows: list[dict[str, str]]) -> list[str]:
    """Model names in the data, sorted."""
    return sorted({row["model"] for row in rows})


def main() -> int:
    """Print the re-verification table."""
    rows = load()
    results = [compare(rows, m) for m in models(rows)]
    adjusted = holm({r.model: r.sign_p for r in results})
    print(f"{len(rows)} scored runs, {results[0].issues} issues per model")
    for r in results:
        print(
            f"{r.model}: {r.plain_rate:.1%} -> {r.skills_rate:.1%} "
            f"({r.delta * 100:+.1f}pp, 95% CI {r.ci_low * 100:+.1f} to "
            f"{r.ci_high * 100:+.1f}); issues better/worse/tied "
            f"{r.better}/{r.worse}/{r.tied}; sign p={r.sign_p:.3f}, "
            f"Holm p={adjusted[r.model]:.3f}; issues for 80% power at 5pp: "
            f"{issues_for_power(r.diff_sd, 0.05)}"
        )
    print("runs without a cost record:", missing_cost(rows))
    print("two-draw issues whose draws disagree:", draw_disagreement(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
