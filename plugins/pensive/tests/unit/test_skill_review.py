"""skill_review.py turns the skill execution logs into the /skill-review report.

The command documented flags and JSON output with no code behind them, so
each run computed the numbers by hand from hundreds of log lines.
"""

from __future__ import annotations

import importlib.util
import itertools
import json
from pathlib import Path

import pytest
from scripts.skill_review import _band, main, stability_gap, summarize

ABSTRACT_STABILITY = (
    Path(__file__).resolve().parents[3]
    / "abstract"
    / "hooks"
    / "shared"
    / "stability.py"
)


def _log(store: Path, skill: str, *entries: dict) -> None:
    plugin, name = skill.split(":", 1)
    path = store / plugin / name / "2026-03-01.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        for entry in entries:
            f.write(json.dumps({"skill": skill, **entry}) + "\n")


def _run(n: int, outcome: str = "success", session: str = "a1b2", **kw) -> dict:
    return {
        "timestamp": f"2026-03-01T00:{n:02d}:00+00:00",
        "outcome": outcome,
        "duration_ms": kw.pop("ms", 100),
        "context": {"session_id": session},
        "error": kw.pop("error", None),
    }


@pytest.fixture
def store(tmp_path: Path) -> Path:
    s = tmp_path / "logs"
    _log(s, "demo:steady", *(_run(i) for i in range(6)))
    flaky = [
        _run(i, "failure" if i % 2 else "success", error=f"e{i}") for i in range(6)
    ]
    _log(s, "demo:flaky", *flaky)
    _log(s, "other:tool", _run(1, ms=None), _run(2, ms=300))
    # Fixture runs that leaked into the live store (Discussion #654).
    _log(s, "demo:steady", *(_run(30 + i, "failure", "test-session") for i in range(9)))
    with (s / "demo" / "steady" / "2026-03-01.jsonl").open("a") as day:
        day.write("not json\n[]\n")
    return s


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
    long = [1, 0, 0, 1, 1] * 6
    assert stability_gap(long) == abstract.stability_gap(long)


def test_summary_excludes_test_sessions_and_untimed_runs(store: Path) -> None:
    by_skill = {s["skill"]: s for s in summarize(store)}

    steady = by_skill["demo:steady"]
    assert (steady["executions"], steady["success_rate"], steady["stability_gap"]) == (
        6,
        1.0,
        0.0,
    )
    assert steady["band"] == "healthy"
    flaky = by_skill["demo:flaky"]
    assert flaky["stability_gap"] == 0.6
    assert flaky["recent_failures"] == ["e5", "e3", "e1"]
    tool = by_skill["other:tool"]
    assert (tool["timed_runs"], tool["median_load_ms"]) == (1, 300)


@pytest.mark.parametrize(
    ("gap", "band"),
    [
        (0.0, "healthy"),
        (0.19, "healthy"),
        (0.2, "monitor"),
        (0.3, "monitor"),
        (0.31, "unstable"),
        (0.5, "unstable"),
        (0.51, "critical"),
    ],
)
def test_band_thresholds(gap: float, band: str) -> None:
    assert _band(gap) == band


def test_a_line_that_is_not_utf8_costs_only_itself(store: Path) -> None:
    with (store / "other" / "tool" / "2026-03-01.jsonl").open("ab") as day:
        day.write(b"\xff\xfe torn\n")

    executions = {s["skill"]: s["executions"] for s in summarize(store)}

    assert executions == {"demo:steady": 6, "demo:flaky": 6, "other:tool": 2}


def test_json_unstable_only(store: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--log-dir", str(store), "--unstable-only", "--format", "json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [r["skill"] for r in rows] == ["demo:flaky"]
    assert rows[0]["band"] == "critical"


def test_top_and_skill_filters(store: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(["--log-dir", str(store), "--top", "1", "--format", "json"])
    assert len(json.loads(capsys.readouterr().out)) == 1
    main(["--log-dir", str(store), "--skill", "other:tool", "--format", "json"])
    assert [r["skill"] for r in json.loads(capsys.readouterr().out)] == ["other:tool"]
    main(["--log-dir", str(store), "--plugin", "demo", "--format", "json"])
    assert {r["skill"] for r in json.loads(capsys.readouterr().out)} == {
        "demo:steady",
        "demo:flaky",
    }


def test_all_plugins_and_text(store: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(["--log-dir", str(store), "--all-plugins", "--format", "json"])
    plugins = {p["plugin"]: p for p in json.loads(capsys.readouterr().out)}
    assert plugins["demo"]["skills"] == 2
    assert plugins["demo"]["executions"] == 12
    assert plugins["demo"]["unstable"] == 1

    main(["--log-dir", str(store), "--recommendations"])
    out = capsys.readouterr().out
    assert "CRITICAL" in out and "demo:flaky" in out
    assert "Skill-tool load time" in out


def test_empty_store(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--log-dir", str(tmp_path / "absent")]) == 0
    assert "No skill executions" in capsys.readouterr().out
