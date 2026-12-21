"""Phase 2 against the log store abstract's hooks actually write.

The analyzer globbed ``*.jsonl`` at the store root and read a ``metrics``
key. The logger writes ``<plugin>/<skill>/<date>.jsonl`` and calls the key
``continual_metrics``, so against a real store every list came back empty.
"""

from __future__ import annotations

import json
from pathlib import Path

from update_plugins_modules.performance_analysis import PerformanceAnalyzer

TS = "2099-01-01T00:00:{:02d}+00:00"


def _write(store: Path, entries: list[dict]) -> None:
    """Write entries where the skill logger puts them."""
    for entry in entries:
        plugin, skill = entry["skill"].split(":", 1)
        day = store / plugin / skill / "2099-01-01.jsonl"
        day.parent.mkdir(parents=True, exist_ok=True)
        with day.open("a") as f:
            f.write(json.dumps(entry) + "\n")


def _entry(n: int, outcome: str, gap: float, session: str = "a1b2") -> dict:
    return {
        "skill": "demo:wobbly",
        "timestamp": TS.format(n),
        "outcome": outcome,
        "continual_metrics": {"stability_gap": gap},
        "context": {"session_id": session},
    }


def test_reads_the_nested_layout_the_logger_writes(tmp_path: Path) -> None:
    _write(tmp_path, [_entry(i, "failure", 0.6) for i in range(5)])

    result = PerformanceAnalyzer(log_dir=tmp_path).analyze_plugin("demo", days=36500)

    assert result["recent_failures"] == [{"skill": "demo:wobbly", "failures": 5}]
    assert result["unstable_skills"] == [{"skill": "demo:wobbly", "stability_gap": 0.6}]


def test_the_latest_gap_decides_not_the_average(tmp_path: Path) -> None:
    """Each entry carries the gap as of that run, so the newest is current.

    Averaging the snapshots kept a skill flagged long after it recovered.
    """
    early = [_entry(i, "failure", 0.8) for i in range(5)]
    _write(tmp_path, [*early, _entry(9, "success", 0.0)])

    result = PerformanceAnalyzer(log_dir=tmp_path).analyze_plugin("demo", days=36500)

    assert result["unstable_skills"] == []


def test_test_sessions_are_not_real_usage(tmp_path: Path) -> None:
    """Fixture runs once wrote into the live store (Discussion #654)."""
    fixtures = [_entry(i, "failure", 1.0, session="test-session") for i in range(8)]
    _write(tmp_path, [*fixtures, _entry(9, "success", 0.0)])

    result = PerformanceAnalyzer(log_dir=tmp_path).analyze_plugin("demo", days=36500)

    assert result == {
        "unstable_skills": [],
        "recent_failures": [],
        "low_success_rate": [],
    }
