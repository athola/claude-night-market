"""Phase 2 against the log store abstract's hooks actually write.

The analyzer globbed ``*.jsonl`` at the store root and read a ``metrics``
key. The logger writes ``<plugin>/<skill>/<date>.jsonl`` and calls the key
``continual_metrics``, so against a real store every list came back empty.
"""

from __future__ import annotations

import importlib.util
import itertools
import json
from pathlib import Path

import pytest
from update_plugins_modules.performance_analysis import (
    PerformanceAnalyzer,
    stability_gap,
)

TS = "2099-01-01T00:00:{:02d}+00:00"
ABSTRACT_STABILITY = (
    Path(__file__).resolve().parents[3] / "abstract/hooks/shared/stability.py"
)


def _write(store: Path, entries: list[dict]) -> None:
    """Write entries where the skill logger puts them."""
    for entry in entries:
        plugin, skill = entry["skill"].split(":", 1)
        day = store / plugin / skill / "2099-01-01.jsonl"
        day.parent.mkdir(parents=True, exist_ok=True)
        with day.open("a") as f:
            f.write(json.dumps(entry) + "\n")


def _entry(n: int, outcome: str, gap: float = 0.0, session: str = "a1b2") -> dict:
    return {
        "skill": "demo:wobbly",
        "timestamp": TS.format(n),
        "outcome": outcome,
        "continual_metrics": {"stability_gap": gap},
        "context": {"session_id": session},
    }


def _analyze(store: Path) -> dict:
    return PerformanceAnalyzer(log_dir=store).analyze_plugin("demo", days=36500)


def test_reads_the_nested_layout_the_logger_writes(tmp_path: Path) -> None:
    _write(tmp_path, [_entry(i, "failure") for i in range(5)])

    result = _analyze(tmp_path)

    assert result["recent_failures"] == [{"skill": "demo:wobbly", "failures": 5}]
    assert result["unstable_skills"] == [{"skill": "demo:wobbly", "stability_gap": 1.0}]


@pytest.mark.parametrize("torn", [b'{"skill": "demo:wob\n', b"\xff\xfe\n"])
def test_a_torn_line_costs_only_itself(tmp_path: Path, torn: bytes) -> None:
    """The runs logged after a half-written line still count."""
    _write(tmp_path, [_entry(i, "success") for i in range(2)])
    with (tmp_path / "demo" / "wobbly" / "2099-01-01.jsonl").open("ab") as day:
        day.write(torn)
    _write(tmp_path, [_entry(i, "failure") for i in range(2, 8)])

    result = _analyze(tmp_path)

    assert result["recent_failures"] == [{"skill": "demo:wobbly", "failures": 6}]
    assert result["unstable_skills"] == [{"skill": "demo:wobbly", "stability_gap": 1.0}]


def test_one_stray_failure_is_not_instability(tmp_path: Path) -> None:
    runs = ["success", "failure", "success", "success", "success", "success"]
    _write(tmp_path, [_entry(i, o) for i, o in enumerate(runs)])

    assert _analyze(tmp_path)["unstable_skills"] == []


def test_gap_comes_from_the_outcomes_not_a_stored_snapshot(tmp_path: Path) -> None:
    """A snapshot can carry a polluted history or the retired formula."""
    _write(tmp_path, [_entry(i, "success", gap=0.39) for i in range(6)])

    assert _analyze(tmp_path)["unstable_skills"] == []


def test_test_sessions_are_not_real_usage(tmp_path: Path) -> None:
    """Fixture runs once wrote into the live store (Discussion #654)."""
    fixtures = [_entry(i, "failure", session="test-session") for i in range(8)]
    _write(tmp_path, [*fixtures, _entry(9, "success")])

    assert _analyze(tmp_path) == {
        "unstable_skills": [],
        "recent_failures": [],
        "low_success_rate": [],
    }


def test_gap_matches_abstract_for_every_short_sequence() -> None:
    """The formula is copied, since plugins cannot import each other."""
    spec = importlib.util.spec_from_file_location(
        "abstract_stability", ABSTRACT_STABILITY
    )
    assert spec is not None and spec.loader is not None
    abstract = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(abstract)
    for n in range(12):
        for runs in itertools.product((0, 1), repeat=n):
            assert stability_gap(list(runs)) == abstract.stability_gap(list(runs))
