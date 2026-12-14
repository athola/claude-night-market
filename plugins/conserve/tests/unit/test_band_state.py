"""The per-session alert hooks speak on an upward band crossing, not every call.

context_warning runs before every Write, Edit, Bash, Skill and Task, and
tool_output_summarizer after every Bash, Read and Grep. Both compare a
level that only grows within a session against fixed thresholds, so
before this gate each repeated its alert on every call once the level
was past a threshold.
"""

from __future__ import annotations

import importlib
import io
import json
import os
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[2] / "hooks"
sys.path.insert(0, str(HOOKS))

# Imported by name after the path insert: ruff flags import statements here.
context_warning = importlib.import_module("context_warning")
tool_output_summarizer = importlib.import_module("tool_output_summarizer")
band_state = importlib.import_module("shared.band_state")
announce_on_rise = band_state.announce_on_rise


class TestAnnounceOnRise:
    """Feature: a band is announced once per rise, and re-arms on a drop."""

    @pytest.mark.unit
    def test_first_nonzero_band_is_announced(self) -> None:
        """Scenario: a session reaches a band for the first time."""
        assert announce_on_rise("k", "s1", 1) is True

    @pytest.mark.unit
    def test_the_same_band_again_is_silent(self) -> None:
        """Scenario: the next call finds the session still in that band."""
        announce_on_rise("k", "s1", 1)
        assert announce_on_rise("k", "s1", 1) is False

    @pytest.mark.unit
    def test_a_higher_band_is_announced(self) -> None:
        """Scenario: usage climbs from WARNING to CRITICAL."""
        announce_on_rise("k", "s1", 1)
        assert announce_on_rise("k", "s1", 2) is True

    @pytest.mark.unit
    def test_a_drop_rearms_the_band_silently(self) -> None:
        """Scenario: compaction drops usage, and later it climbs again."""
        announce_on_rise("k", "s1", 2)
        assert announce_on_rise("k", "s1", 0) is False
        assert announce_on_rise("k", "s1", 1) is True

    @pytest.mark.unit
    def test_sessions_and_kinds_are_independent(self) -> None:
        """Scenario: a second session, or a second hook, has its own memory."""
        announce_on_rise("k", "s1", 1)
        assert announce_on_rise("k", "s2", 1) is True
        assert announce_on_rise("other", "s1", 1) is True

    @pytest.mark.unit
    def test_no_key_announces_every_nonzero_band(self) -> None:
        """Scenario: the payload names no session, so there is nothing to recall."""
        assert announce_on_rise("k", None, 1) is True
        assert announce_on_rise("k", None, 1) is True
        assert announce_on_rise("k", None, 0) is False

    @pytest.mark.unit
    def test_unwritable_state_still_announces(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Scenario: the state directory cannot be created."""
        blocker = tmp_path / "file"
        blocker.write_text("")
        monkeypatch.setenv("CONSERVE_STATE_DIR", str(blocker / "state"))
        assert announce_on_rise("k", "s1", 1) is True
        assert announce_on_rise("k", "s1", 1) is True

    @pytest.mark.unit
    def test_a_symlinked_state_file_is_refused(self, tmp_path: Path) -> None:
        """Scenario: a planted symlink cannot redirect the state write."""
        victim = tmp_path / "victim"
        victim.write_text("keep")
        band_state._band_path("k", "s1").symlink_to(victim)
        assert announce_on_rise("k", "s1", 1) is True
        assert victim.read_text() == "keep"

    @pytest.mark.unit
    def test_state_dir_defaults_to_a_per_user_temp_dir(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Scenario: no override is set."""
        monkeypatch.delenv("CONSERVE_STATE_DIR")
        monkeypatch.setattr(band_state.tempfile, "gettempdir", lambda: str(tmp_path))
        assert band_state.state_dir() == tmp_path / f"conserve-{os.geteuid()}"


def _run(module, payload: dict, monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    out: list[str] = []
    monkeypatch.setattr("builtins.print", out.append)
    assert module.main() == 0
    return json.loads(out[0]) if out else {}


class TestContextWarningSpeaksOnCrossing:
    """Feature: the context warning reaches the model once per band."""

    @pytest.mark.unit
    def test_repeat_calls_in_one_band_inject_once(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: five tool calls at 45% inject the WARNING once."""
        monkeypatch.setenv("CLAUDE_CONTEXT_USAGE", "0.45")
        payload = {"session_id": "sess-a"}
        results = [_run(context_warning, payload, monkeypatch) for _ in range(5)]
        injected = [
            r for r in results if "additionalContext" in r["hookSpecificOutput"]
        ]
        assert len(injected) == 1
        assert "WARNING" in injected[0]["hookSpecificOutput"]["additionalContext"]

    @pytest.mark.unit
    def test_climbing_into_critical_injects_again(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: usage moves from 45% to 60%."""
        payload = {"session_id": "sess-b"}
        monkeypatch.setenv("CLAUDE_CONTEXT_USAGE", "0.45")
        _run(context_warning, payload, monkeypatch)
        monkeypatch.setenv("CLAUDE_CONTEXT_USAGE", "0.60")
        out = _run(context_warning, payload, monkeypatch)
        assert "CRITICAL" in out["hookSpecificOutput"]["additionalContext"]

    @pytest.mark.unit
    def test_falling_back_then_climbing_injects_again(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: compaction takes usage to 10%, then it grows to 45%."""
        payload = {"session_id": "sess-c"}
        for usage in ("0.45", "0.10"):
            monkeypatch.setenv("CLAUDE_CONTEXT_USAGE", usage)
            _run(context_warning, payload, monkeypatch)
        monkeypatch.setenv("CLAUDE_CONTEXT_USAGE", "0.45")
        out = _run(context_warning, payload, monkeypatch)
        assert "additionalContext" in out["hookSpecificOutput"]

    @pytest.mark.unit
    def test_transcript_path_keys_a_payload_without_session_id(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Scenario: the payload carries only a transcript path."""
        monkeypatch.setenv("CLAUDE_CONTEXT_USAGE", "0.45")
        payload = {"transcript_path": str(tmp_path / "t.jsonl")}
        first = _run(context_warning, payload, monkeypatch)
        second = _run(context_warning, payload, monkeypatch)
        assert "additionalContext" in first["hookSpecificOutput"]
        assert "additionalContext" not in second["hookSpecificOutput"]


def _bloated_session(tmp_path: Path, size: int) -> Path:
    session = tmp_path / "s.jsonl"
    row = {"message": {"content": [{"type": "tool_result", "content": "x" * size}]}}
    session.write_text(json.dumps(row) + "\n")
    return session


class TestToolOutputWarningSpeaksOnCrossing:
    """Feature: the accumulated-output warning reaches the model once per band."""

    @pytest.mark.unit
    def test_repeat_calls_past_the_threshold_inject_once(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Scenario: three Bash calls with the session already past 100KB."""
        session = _bloated_session(
            tmp_path, tool_output_summarizer.BLOAT_WARNING_THRESHOLD + 1000
        )
        monkeypatch.setattr(
            tool_output_summarizer, "resolve_session_file", lambda _t=None: session
        )
        results = [
            _run(tool_output_summarizer, {"tool_name": "Bash"}, monkeypatch)
            for _ in range(3)
        ]
        assert "CRITICAL" in results[0]["hookSpecificOutput"]["additionalContext"]
        assert results[1:] == [{}, {}]

    @pytest.mark.unit
    def test_warning_then_critical_injects_twice(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Scenario: the session grows from the warning band into critical."""
        threshold = tool_output_summarizer.BLOAT_WARNING_THRESHOLD
        session = _bloated_session(tmp_path, int(threshold * 0.9))
        monkeypatch.setattr(
            tool_output_summarizer, "resolve_session_file", lambda _t=None: session
        )
        first = _run(tool_output_summarizer, {"tool_name": "Bash"}, monkeypatch)
        _bloated_session(tmp_path, threshold + 1000)
        second = _run(tool_output_summarizer, {"tool_name": "Bash"}, monkeypatch)
        assert "WARNING" in first["hookSpecificOutput"]["additionalContext"]
        assert "CRITICAL" in second["hookSpecificOutput"]["additionalContext"]
