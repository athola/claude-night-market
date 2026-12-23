"""Pin the re-verification of Olson's Superpowers benchmark.

Olson's post reports six solve rates. The first test holds the analysis to
them, so a change to the pooling that drifts from his method fails here.
The rest pin the uncertainty this repository cites when it argues from
that benchmark: if an interval, a p-value or a power figure moves, the
claims built on it in the CHANGELOG and the PR that cut the scaffolding
need rereading.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "benchmarks" / "superpowers_replication" / "analyze.py"


@pytest.fixture(scope="module")
def analyze():
    spec = importlib.util.spec_from_file_location("sp_analyze", MODULE)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolve their module through sys.modules at class creation
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def results(analyze):
    rows = analyze.load()
    return {m: analyze.compare(rows, m) for m in analyze.models(rows)}


def test_reproduces_the_published_solve_rates(analyze, results):
    """Given Olson's per-run scores, the pooled rates match his post."""
    published = {
        "gpt-6.2-sol": (0.655, 0.548),
        "gpt-6.1-terra": (0.560, 0.536),
        "gpt-6-luna": (0.274, 0.345),
    }
    assert len(analyze.load()) == 432
    for model, (plain, skills) in published.items():
        assert round(results[model].plain_rate, 3) == plain
        assert round(results[model].skills_rate, 3) == skills
        assert results[model].issues == 42


def test_only_sols_drop_excludes_zero(results):
    """The 95% interval excludes zero for Sol and for no other model."""
    intervals = {
        m: (round(r.ci_low, 3), round(r.ci_high, 3)) for m, r in results.items()
    }
    assert intervals == {
        "gpt-6.2-sol": (-0.190, -0.034),
        "gpt-6.1-terra": (-0.116, 0.069),
        "gpt-6-luna": (-0.056, 0.194),
    }


def test_issue_counts_and_p_values_match_the_readme(analyze, results):
    """The README's better/worse/tied, sign test and Holm columns."""
    counts = {m: (r.better, r.worse, r.tied) for m, r in results.items()}
    assert counts == {
        "gpt-6.2-sol": (1, 8, 33),
        "gpt-6.1-terra": (3, 4, 35),
        "gpt-6-luna": (8, 5, 29),
    }
    signs = {m: round(r.sign_p, 3) for m, r in results.items()}
    assert signs == {"gpt-6.2-sol": 0.039, "gpt-6.1-terra": 1.0, "gpt-6-luna": 0.581}
    adjusted = analyze.holm({m: r.sign_p for m, r in results.items()})
    assert adjusted["gpt-6.1-terra"] == adjusted["gpt-6-luna"] == 1.0


def test_a_lower_level_gives_a_narrower_interval(analyze):
    """PREREG.md's primary test reads a 90% interval from this function."""
    diffs = [float(i % 5 - 2) for i in range(40)]
    clusters = [f"repo{i // 2}" for i in range(40)]
    low95, high95 = analyze.clustered_bootstrap(diffs, clusters)
    low90, high90 = analyze.clustered_bootstrap(diffs, clusters, level=0.90)
    assert low95 < low90 < high90 < high95


def test_sols_drop_does_not_survive_holm(analyze, results):
    """Sol's sign test passes at 0.05 alone and fails after Holm."""
    sol = results["gpt-6.2-sol"]
    assert (sol.better, sol.worse, sol.tied) == (1, 8, 33)
    assert round(sol.sign_p, 3) == 0.039
    adjusted = analyze.holm({m: r.sign_p for m, r in results.items()})
    assert round(adjusted["gpt-6.2-sol"], 3) == 0.117
    assert adjusted["gpt-6-luna"] == 1.0


def test_forty_two_issues_cannot_resolve_a_five_point_effect(analyze, results):
    """At the observed spread a 5pp effect needs hundreds of issues."""
    needed = {m: analyze.issues_for_power(r.diff_sd, 0.05) for m, r in results.items()}
    assert needed == {"gpt-6.2-sol": 245, "gpt-6.1-terra": 298, "gpt-6-luna": 508}


def test_cost_medians_rest_on_partial_records(analyze):
    """Only Luna with skills has a cost for a minority of its 72 runs."""
    missing = analyze.missing_cost(analyze.load())
    assert missing == {
        ("gpt-6-luna", "plain"): 32,
        ("gpt-6-luna", "settled"): 56,
        ("gpt-6.1-terra", "plain"): 32,
        ("gpt-6.1-terra", "settled"): 30,
        ("gpt-6.2-sol", "plain"): 32,
        ("gpt-6.2-sol", "settled"): 30,
    }


def test_draws_of_one_arm_disagree_often(analyze):
    """Two draws of the same issue and workflow flip on 12% to 18%."""
    flips = analyze.draw_disagreement(analyze.load())
    assert round(flips["plain"], 3) == 0.122
    assert round(flips["settled"], 3) == 0.178


@pytest.mark.parametrize(
    ("better", "worse", "expected"),
    [(0, 0, 1.0), (5, 5, 1.0), (0, 6, 0.03125), (1, 8, 0.0390625)],
)
def test_exact_sign_test_edge_cases(analyze, better, worse, expected):
    """No discordant issues gives p=1; a clean sweep of n gives 2/2**n."""
    assert analyze.exact_sign_test(better, worse) == pytest.approx(expected)


def test_holm_is_monotone_and_capped(analyze):
    """Adjusted p-values never decrease with rank and never exceed 1."""
    adjusted = analyze.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": 0.9})
    assert adjusted == pytest.approx({"a": 0.04, "c": 0.09, "b": 0.09, "d": 0.9})
    assert analyze.holm({"x": 0.6, "y": 0.7}) == {"x": 1.0, "y": 1.0}
