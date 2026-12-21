"""rebuild_skill_history.py recomputes .history.json from the JSONL logs.

The history keeps only per-skill outcome lists, with no session ids, so the
fixture runs that leaked into the live store (Discussion #654) cannot be
told apart there. The logs carry the session, so the history is rebuilt
from them with synthetic sessions left out.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.rebuild_skill_history import main, rebuild_history


def _log(store: Path, skill: str, day: str, *entries: dict) -> None:
    plugin, name = skill.split(":", 1)
    path = store / plugin / name / f"{day}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        for entry in entries:
            f.write(json.dumps({"skill": skill, **entry}) + "\n")


def _run(n: int, outcome: str, session: str | None, ms: int | None = 100) -> dict:
    entry: dict = {
        "timestamp": f"2026-03-01T00:00:{n:02d}+00:00",
        "outcome": outcome,
        "duration_ms": ms,
    }
    if session is not None:
        entry["context"] = {"session_id": session}
    return entry


@pytest.fixture
def store(tmp_path: Path) -> Path:
    s = tmp_path / "logs"
    _log(
        s,
        "abstract:skill-auditor",
        "2026-03-01",
        _run(3, "success", "a1b2", ms=120),
        _run(1, "failure", "test-session"),
        _run(2, "failure", "test-session"),
        # A legacy entry from before the logger recorded a context.
        _run(0, "success", None, ms=None),
    )
    _log(s, "tome:research", "2026-03-01", _run(5, "failure", "c3d4", ms=90))
    (s / "tome" / "research" / "2026-03-01.jsonl").open("a").write("{broken\n")
    return s


def test_rebuild_drops_test_sessions_and_orders_by_time(store: Path) -> None:
    assert rebuild_history(store) == {
        "abstract:skill-auditor": {"accuracies": [1, 1], "durations": [120]},
        "tome:research": {"accuracies": [0], "durations": [90]},
    }


def test_dry_run_reports_and_changes_nothing(
    store: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    history = store / ".history.json"
    original = json.dumps(
        {"abstract:skill-auditor": {"accuracies": [0, 1, 0, 0, 1], "durations": []}}
    )
    history.write_text(original)

    assert main(["--log-dir", str(store)]) == 0

    assert history.read_text() == original
    out = capsys.readouterr().out
    assert "abstract:skill-auditor: 5 runs, gap 0.60 -> 2 runs, gap 0.00" in out
    assert "--apply" in out


def test_apply_backs_up_then_replaces(store: Path) -> None:
    history = store / ".history.json"
    history.write_text('{"gone:skill": {"accuracies": [0], "durations": []}}')

    assert main(["--log-dir", str(store), "--apply"]) == 0

    assert json.loads(history.read_text()) == rebuild_history(store)
    backup = store / ".history.json.pre-rebuild"
    assert json.loads(backup.read_text()) == {
        "gone:skill": {"accuracies": [0], "durations": []}
    }
