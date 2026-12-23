"""skill_history.py lists recent skill executions for /skill-history."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

import pytest
from scripts.skill_history import main

if TYPE_CHECKING:
    from pathlib import Path

NOW = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)


def _log(store: Path, skill: str, when: datetime, outcome: str, **kw) -> None:
    plugin, name = skill.split(":", 1)
    path = store / plugin / name / f"{when:%Y-%m-%d}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": when.isoformat(),
        "skill": skill,
        "outcome": outcome,
        "duration_ms": kw.get("ms", 100),
        "error": kw.get("error"),
        "context": {"session_id": kw.get("session", "a1b2"), "tool_input": {}},
    }
    with path.open("a") as f:
        f.write(json.dumps(entry) + "\n")


@pytest.fixture
def store(tmp_path: Path) -> Path:
    s = tmp_path / "logs"
    _log(s, "demo:a", NOW - timedelta(minutes=10), "success")
    _log(s, "demo:b", NOW - timedelta(minutes=5), "failure", error="boom")
    _log(s, "other:c", NOW - timedelta(days=3), "success", ms=None)
    _log(s, "demo:a", NOW - timedelta(minutes=1), "failure", session="test-x")
    return s


def _json(capsys: pytest.CaptureFixture[str], *argv: str) -> list[dict]:
    assert main([*argv, "--format", "json"], now=NOW) == 0
    return json.loads(capsys.readouterr().out)


def test_newest_first_without_test_sessions(store: Path, capsys) -> None:
    rows = _json(capsys, "--log-dir", str(store))
    assert [r["skill"] for r in rows] == ["demo:b", "demo:a", "other:c"]


def test_filters(store: Path, capsys) -> None:
    assert [
        r["skill"] for r in _json(capsys, "--log-dir", str(store), "--last", "1h")
    ] == [
        "demo:b",
        "demo:a",
    ]
    assert [
        r["skill"] for r in _json(capsys, "--log-dir", str(store), "--plugin", "other")
    ] == ["other:c"]
    failures = _json(capsys, "--log-dir", str(store), "--failures-only")
    assert [(r["skill"], r["error"]) for r in failures] == [("demo:b", "boom")]
    assert (
        _json(capsys, "--log-dir", str(store), "--skill", "demo:a")[0]["skill"]
        == "demo:a"
    )


def test_last_cuts_within_one_day(store: Path, capsys) -> None:
    _log(store, "demo:a", NOW - timedelta(hours=2), "failure", error="earlier today")

    rows = _json(capsys, "--log-dir", str(store), "--last", "1h")

    assert [r["skill"] for r in rows] == ["demo:b", "demo:a"]
    assert "earlier today" not in {r["error"] for r in rows}


def test_a_line_that_is_not_utf8_costs_only_itself(store: Path, capsys) -> None:
    with (store / "demo" / "b" / f"{NOW:%Y-%m-%d}.jsonl").open("ab") as day:
        day.write(b"\xff\xfe torn\n")

    rows = _json(capsys, "--log-dir", str(store))

    assert [r["skill"] for r in rows] == ["demo:b", "demo:a", "other:c"]


def test_text_marks_outcome_and_untimed(store: Path, capsys) -> None:
    assert main(["--log-dir", str(store), "--context"], now=NOW) == 0
    out = capsys.readouterr().out
    assert "demo:b  FAIL  100ms  boom" in out
    assert "other:c  ok  untimed" in out
    assert "session a1b2" in out


def test_bad_window_is_rejected(store: Path) -> None:
    with pytest.raises(SystemExit):
        main(["--log-dir", str(store), "--last", "soon"], now=NOW)
