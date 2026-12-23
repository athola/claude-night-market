"""Tests for tool_output_summarizer hook."""

from __future__ import annotations

import io
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest

# Add hooks directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "hooks"))

import tool_output_summarizer as summarizer
from tool_output_summarizer import (
    BLOAT_WARNING_THRESHOLD,
    assess_output_bloat,
    format_hook_output,
    get_session_output_size,
    main,
)


def _in_message(entry: dict) -> dict:
    """Wrap a role/content pair the way Claude Code writes a transcript row."""
    return {"type": entry["role"], "message": entry}


class TestToolOutputSummarizer:
    """Feature: Tool Output Summarization.

    As a Claude Code user
    I want warnings when tool outputs are accumulating bloat
    So that I can proactively manage context before hitting limits
    """

    @pytest.mark.unit
    def test_no_warning_for_small_outputs(self, tmp_path: Path):
        """Scenario: Small cumulative output generates no warning.

        Given cumulative output size is under threshold
        When the hook runs
        Then no warning is generated
        """
        # Arrange - small output size
        session_file = tmp_path / "session.jsonl"
        session_file.write_text("small content")

        # Act
        result = assess_output_bloat(session_file, BLOAT_WARNING_THRESHOLD + 1000)

        # Assert
        assert result["severity"] == "ok"

    @pytest.mark.unit
    def test_warning_for_approaching_threshold(self, tmp_path: Path):
        """Scenario: Output approaching threshold triggers warning.

        Given cumulative output size is 75% of threshold
        When the hook runs
        Then a warning is generated with recommendations
        """
        # Arrange - output at 80% of threshold in JSONL format
        session_file = tmp_path / "session.jsonl"
        large_content = "x" * int(BLOAT_WARNING_THRESHOLD * 0.8)
        entry = {
            "role": "assistant",
            "content": [{"type": "tool_result", "content": large_content}],
        }
        with open(session_file, "w") as f:
            f.write(json.dumps(_in_message(entry)) + "\n")

        # Act
        result = assess_output_bloat(session_file, BLOAT_WARNING_THRESHOLD)

        # Assert
        assert result["severity"] == "warning"
        assert "recommendations" in result
        assert len(result["recommendations"]) > 0

    @pytest.mark.unit
    def test_critical_at_threshold(self, tmp_path: Path):
        """Scenario: Output at threshold triggers critical warning.

        Given cumulative output size exceeds threshold
        When the hook runs
        Then a critical warning is generated
        """
        # Arrange - output exceeds threshold in JSONL format
        session_file = tmp_path / "session.jsonl"
        large_content = "x" * (BLOAT_WARNING_THRESHOLD + 1000)
        entry = {
            "role": "assistant",
            "content": [{"type": "tool_result", "content": large_content}],
        }
        with open(session_file, "w") as f:
            f.write(json.dumps(_in_message(entry)) + "\n")

        # Act
        result = assess_output_bloat(session_file, BLOAT_WARNING_THRESHOLD)

        # Assert
        assert result["severity"] == "critical"
        assert "/clear" in str(result["recommendations"]).lower()

    @pytest.mark.unit
    def test_hook_output_format(self):
        """Scenario: Hook output is properly formatted.

        Given a bloat assessment result
        When formatted for hook output
        Then it contains hookSpecificOutput with correct structure
        """
        # Arrange
        assessment = {
            "severity": "warning",
            "bytes_accumulated": 50000,
            "threshold": 100000,
            "recommendations": ["Consider clearing context"],
        }

        # Act
        output = format_hook_output(assessment)

        # Assert
        assert "hookSpecificOutput" in output
        assert output["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
        assert "additionalContext" in output["hookSpecificOutput"]

    @pytest.mark.unit
    def test_tracks_cumulative_across_tools(self, tmp_path: Path):
        """Scenario: Hook tracks cumulative output across multiple tool calls.

        Given multiple tool calls have accumulated output
        When the hook runs
        Then it reports total accumulated size
        """
        # Arrange - simulate session with multiple tool outputs
        session_file = tmp_path / "session.jsonl"
        entries = [
            {"role": "user", "content": "read file"},
            {
                "role": "assistant",
                "content": [{"type": "tool_result", "content": "x" * 1000}],
            },
            {"role": "user", "content": "another read"},
            {
                "role": "assistant",
                "content": [{"type": "tool_result", "content": "y" * 2000}],
            },
        ]
        with open(session_file, "w") as f:
            for entry in entries:
                f.write(json.dumps(_in_message(entry)) + "\n")

        # Act
        size = get_session_output_size(session_file)

        # Assert - should count tool result content
        assert size >= 3000  # At least the content we added

    @pytest.mark.unit
    def test_resolve_session_file_returns_none_when_no_projects(self, tmp_path: Path):
        """Scenario: Session file resolution returns None when no projects exist.

        Given CLAUDE_HOME points to a directory without projects
        When resolve_session_file is called
        Then None is returned
        """
        # Arrange - set CLAUDE_HOME to temp directory without projects
        original_env = os.environ.get("CLAUDE_HOME")
        os.environ["CLAUDE_HOME"] = str(tmp_path)

        try:
            # Act
            result = summarizer.resolve_session_file()

            # Assert
            assert result is None
        finally:
            if original_env:
                os.environ["CLAUDE_HOME"] = original_env
            else:
                os.environ.pop("CLAUDE_HOME", None)

    @pytest.mark.unit
    def test_resolve_session_file_finds_by_session_id(self, tmp_path: Path):
        """Scenario: Session file resolution finds file by session ID.

        Given a project directory with multiple session files
        When resolve_session_file is called with CLAUDE_SESSION_ID
        Then the matching file is returned
        """
        # Arrange - create project structure
        projects_dir = tmp_path / "projects"
        projects_dir.mkdir()
        # Create project dir with cwd-style name
        cwd_path = tmp_path / "myproject"
        cwd_path.mkdir()
        project_dir_name = "-" + re.sub(r"[^A-Za-z0-9]", "-", str(cwd_path))
        project_dir = projects_dir / project_dir_name
        project_dir.mkdir()

        # Create session files
        target_file = project_dir / "session-123.jsonl"
        target_file.write_text('{"role": "user", "content": "test"}')
        other_file = project_dir / "session-456.jsonl"
        other_file.write_text('{"role": "user", "content": "other"}')

        original_home = os.environ.get("CLAUDE_HOME")
        original_session = os.environ.get("CLAUDE_SESSION_ID")
        original_cwd = os.getcwd()

        os.environ["CLAUDE_HOME"] = str(tmp_path)
        os.environ["CLAUDE_SESSION_ID"] = "session-123"

        try:
            # Act
            result = summarizer.resolve_session_file()

            # Assert
            assert result is not None
            assert result.name == "session-123.jsonl"
        finally:
            if original_home:
                os.environ["CLAUDE_HOME"] = original_home
            else:
                os.environ.pop("CLAUDE_HOME", None)
            if original_session:
                os.environ["CLAUDE_SESSION_ID"] = original_session
            else:
                os.environ.pop("CLAUDE_SESSION_ID", None)
            os.chdir(original_cwd)

    @pytest.mark.unit
    def test_get_session_output_size_handles_list_content(self, tmp_path: Path):
        """Scenario: Output size handles list content with text items.

        Given session with tool_result containing list of text items
        When get_session_output_size is called
        Then all text content is counted
        """
        # Arrange - session with list content in tool_result
        session_file = tmp_path / "session.jsonl"
        entry = {
            "role": "assistant",
            "content": [
                {
                    "type": "tool_result",
                    "content": [
                        {"text": "x" * 100},
                        {"text": "y" * 200},
                        "plain string content",
                    ],
                }
            ],
        }
        with open(session_file, "w") as f:
            f.write(json.dumps(_in_message(entry)) + "\n")

        # Act
        size = get_session_output_size(session_file)

        # Assert - should count all content
        assert size >= 300  # 100 + 200 + 20 chars


class TestResolveSessionFileBranches:
    """Branch coverage for resolve_session_file edge cases."""

    @pytest.mark.unit
    def test_fallback_to_most_recent_project_dir(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """Falls back to most recent project dir when cwd doesn't match."""
        projects = tmp_path / "projects"
        projects.mkdir()
        other = projects / "-some-other-project"
        other.mkdir()
        session = other / "session.jsonl"
        session.write_text("{}\n")

        monkeypatch.setenv("CLAUDE_HOME", str(tmp_path))
        monkeypatch.delenv("CLAUDE_SESSION_ID", raising=False)
        assert summarizer.resolve_session_file() == session

    @pytest.mark.unit
    def test_no_jsonl_returns_none(self, tmp_path: Path):
        """Returns None when project dir has no JSONL files."""
        projects = tmp_path / "projects"
        cwd = Path.cwd()
        project_name = re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
        if not project_name.startswith("-"):
            project_name = "-" + project_name
        project_dir = projects / project_name
        project_dir.mkdir(parents=True)

        original_env = os.environ.get("CLAUDE_HOME")
        os.environ["CLAUDE_HOME"] = str(tmp_path)
        try:
            result = summarizer.resolve_session_file()
            assert result is None
        finally:
            if original_env:
                os.environ["CLAUDE_HOME"] = original_env
            else:
                os.environ.pop("CLAUDE_HOME", None)

    @pytest.mark.unit
    def test_fallback_to_most_recent_jsonl(self, tmp_path: Path):
        """Falls back to most recently modified JSONL when no session ID."""
        projects = tmp_path / "projects"
        cwd = Path.cwd()
        project_name = re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
        if not project_name.startswith("-"):
            project_name = "-" + project_name
        project_dir = projects / project_name
        project_dir.mkdir(parents=True)

        f1 = project_dir / "old.jsonl"
        f1.write_text("{}\n")
        f2 = project_dir / "new.jsonl"
        f2.write_text("{}\n")
        now = time.time()
        os.utime(f1, (now - 60, now - 60))
        os.utime(f2, (now, now))

        original_env = os.environ.get("CLAUDE_HOME")
        original_session = os.environ.get("CLAUDE_SESSION_ID")
        os.environ["CLAUDE_HOME"] = str(tmp_path)
        os.environ.pop("CLAUDE_SESSION_ID", None)
        try:
            assert summarizer.resolve_session_file() == f2
        finally:
            if original_env:
                os.environ["CLAUDE_HOME"] = original_env
            else:
                os.environ.pop("CLAUDE_HOME", None)
            if original_session:
                os.environ["CLAUDE_SESSION_ID"] = original_session

    @pytest.mark.unit
    def test_empty_project_dirs_fallback(self, tmp_path: Path):
        """Returns None when projects dir is empty and cwd doesn't match."""
        projects = tmp_path / "projects"
        projects.mkdir()

        original_env = os.environ.get("CLAUDE_HOME")
        os.environ["CLAUDE_HOME"] = str(tmp_path)
        try:
            result = summarizer.resolve_session_file()
            assert result is None
        finally:
            if original_env:
                os.environ["CLAUDE_HOME"] = original_env
            else:
                os.environ.pop("CLAUDE_HOME", None)


class TestGetSessionOutputSizeBranches:
    """Additional branch coverage for get_session_output_size."""

    @pytest.mark.unit
    def test_handles_empty_lines(self, tmp_path: Path):
        """Empty lines in session file are skipped."""
        session = tmp_path / "session.jsonl"
        session.write_text("\n\n{}\n\n")
        size = get_session_output_size(session)
        assert size == 0

    @pytest.mark.unit
    def test_handles_invalid_json(self, tmp_path: Path):
        """Invalid JSON lines are skipped."""
        session = tmp_path / "session.jsonl"
        session.write_text("not json\n{bad json\n")
        size = get_session_output_size(session)
        assert size == 0

    @pytest.mark.unit
    def test_respects_max_bytes(self, tmp_path: Path):
        """Stops reading after max_bytes."""
        session = tmp_path / "session.jsonl"
        entries = []
        for _ in range(100):
            entries.append(
                json.dumps(
                    _in_message(
                        {
                            "role": "assistant",
                            "content": [{"type": "tool_result", "content": "x" * 1000}],
                        }
                    )
                )
            )
        session.write_text("\n".join(entries))
        # With a small max_bytes, should stop early
        size = get_session_output_size(session, max_bytes=500)
        assert size < 100_000

    @pytest.mark.unit
    def test_handles_read_error(self, tmp_path: Path):
        """Returns 0 on OS error."""
        missing = tmp_path / "missing.jsonl"
        size = get_session_output_size(missing)
        assert size == 0

    @pytest.mark.unit
    def test_string_content_not_counted(self, tmp_path: Path):
        """String content (non-tool-result) is not counted."""
        session = tmp_path / "session.jsonl"
        entry = {"role": "user", "content": "plain text message"}
        session.write_text(json.dumps(_in_message(entry)) + "\n")
        size = get_session_output_size(session)
        assert size == 0

    @pytest.mark.unit
    def test_only_tool_result_blocks_are_counted(self, tmp_path: Path):
        """Text and tool_use blocks beside a tool_result add nothing."""
        session = tmp_path / "session.jsonl"
        entry = {
            "role": "user",
            "content": [
                {"type": "text", "text": "t" * 5000},
                {"type": "tool_use", "input": {"q": "u" * 5000}},
                "bare string block",
                {"type": "tool_result", "content": "r" * 42},
            ],
        }
        session.write_text(json.dumps(_in_message(entry)) + "\n")
        assert get_session_output_size(session) == 42


class TestFormatHookOutputBranches:
    """Additional branch coverage for format_hook_output."""

    @pytest.mark.unit
    def test_warning_severity_has_additional_context(self):
        """Warning severity includes additionalContext."""
        assessment = {
            "severity": "warning",
            "bytes_accumulated": 85000,
            "threshold": 100000,
            "recommendations": ["Monitor context growth"],
        }
        output = format_hook_output(assessment)
        ctx = output["hookSpecificOutput"]["additionalContext"]
        assert "WARNING" in ctx
        assert "KB" in ctx

    @pytest.mark.unit
    def test_critical_severity_has_additional_context(self):
        """Critical severity includes additionalContext with KB values."""
        assessment = {
            "severity": "critical",
            "bytes_accumulated": 102400,
            "threshold": 100000,
            "recommendations": ["Clear context"],
        }
        output = format_hook_output(assessment)
        ctx = output["hookSpecificOutput"]["additionalContext"]
        assert "CRITICAL" in ctx
        assert "KB" in ctx


class TestToolOutputSummarizerMain:
    """Entry point integration tests."""

    @pytest.mark.unit
    def test_main_non_tracked_tool(self, monkeypatch: pytest.MonkeyPatch):
        """Non-tracked tools produce no output."""
        hook_input = json.dumps({"tool_name": "Write"})
        monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
        captured: list[str] = []
        monkeypatch.setattr("builtins.print", captured.append)

        rc = main()
        assert rc == 0
        assert len(captured) == 0

    @pytest.mark.unit
    def test_main_bash_tool_no_session(self, monkeypatch: pytest.MonkeyPatch):
        """Bash tool with no session file produces no output."""
        hook_input = json.dumps({"tool_name": "Bash"})
        monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
        monkeypatch.setattr(
            summarizer, "resolve_session_file", lambda _transcript=None: None
        )
        captured: list[str] = []
        monkeypatch.setattr("builtins.print", captured.append)

        rc = main()
        assert rc == 0
        assert len(captured) == 0

    @pytest.mark.unit
    def test_a_subagent_call_does_not_measure_the_parents_transcript(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        """A subagent's payload names the parent's transcript.

        Measured on Claude Code 2.1.347. Bloat read from it is the parent's,
        and announcing it would spend the parent's band.
        """
        hook_input = json.dumps(
            {
                "tool_name": "Bash",
                "session_id": "s-1",
                "transcript_path": "/parent/s-1.jsonl",
                "agent_id": "a-1",
            }
        )
        monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
        asked: list[object] = []
        monkeypatch.setattr(
            summarizer,
            "resolve_session_file",
            lambda transcript=None: asked.append(transcript),
        )
        monkeypatch.setattr("builtins.print", lambda *_a, **_k: None)

        assert main() == 0
        assert asked == []

    @pytest.mark.unit
    def test_main_bash_tool_ok_severity(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """Bash tool with OK output size produces no output."""
        session = tmp_path / "session.jsonl"
        session.write_text(
            json.dumps(_in_message({"role": "user", "content": "hi"})) + "\n"
        )
        hook_input = json.dumps({"tool_name": "Bash"})
        monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
        monkeypatch.setattr(
            summarizer, "resolve_session_file", lambda _transcript=None: session
        )
        captured: list[str] = []
        monkeypatch.setattr("builtins.print", captured.append)

        rc = main()
        assert rc == 0
        assert len(captured) == 0

    @pytest.mark.unit
    def test_main_passes_the_payload_transcript_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """The payload names the transcript, so main hands it to the resolver."""
        seen: list[object] = []

        def _record(transcript_path=None):
            seen.append(transcript_path)

        given = str(tmp_path / "t.jsonl")
        hook_input = json.dumps({"tool_name": "Bash", "transcript_path": given})
        monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
        monkeypatch.setattr(summarizer, "resolve_session_file", _record)
        monkeypatch.setattr("builtins.print", lambda *_a: None)

        assert main() == 0
        assert seen == [given]

    @pytest.mark.unit
    def test_main_bash_tool_warning_severity(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """Bash tool with bloated output outputs warning with additionalContext."""
        session = tmp_path / "session.jsonl"
        large_content = "x" * (BLOAT_WARNING_THRESHOLD + 1000)
        entry = {
            "role": "assistant",
            "content": [{"type": "tool_result", "content": large_content}],
        }
        session.write_text(json.dumps(_in_message(entry)) + "\n")

        hook_input = json.dumps({"tool_name": "Bash"})
        monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
        monkeypatch.setattr(
            summarizer, "resolve_session_file", lambda _transcript=None: session
        )
        captured: list[str] = []
        monkeypatch.setattr("builtins.print", captured.append)

        rc = main()
        assert rc == 0
        output = json.loads(captured[0])
        assert "additionalContext" in output["hookSpecificOutput"]

    @pytest.mark.unit
    def test_main_invalid_json_stdin(self, monkeypatch: pytest.MonkeyPatch):
        """Handles invalid JSON stdin gracefully."""
        monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
        captured: list[str] = []
        monkeypatch.setattr("builtins.print", captured.append)

        rc = main()
        assert rc == 0

    @pytest.mark.unit
    def test_main_read_tool_tracked(self, monkeypatch: pytest.MonkeyPatch):
        """Read tool is tracked (not just Bash)."""
        hook_input = json.dumps({"tool_name": "Read"})
        monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
        monkeypatch.setattr(
            summarizer, "resolve_session_file", lambda _transcript=None: None
        )
        captured: list[str] = []
        monkeypatch.setattr("builtins.print", captured.append)

        rc = main()
        assert rc == 0

    @pytest.mark.unit
    def test_main_grep_tool_tracked(self, monkeypatch: pytest.MonkeyPatch):
        """Grep tool is tracked (not just Bash)."""
        hook_input = json.dumps({"tool_name": "Grep"})
        monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
        monkeypatch.setattr(
            summarizer, "resolve_session_file", lambda _transcript=None: None
        )
        captured: list[str] = []
        monkeypatch.setattr("builtins.print", captured.append)

        rc = main()
        assert rc == 0


def _transcript_entry(role: str, content: object) -> str:
    """One JSONL line in the shape Claude Code writes: fields under message."""
    return json.dumps({"type": role, "message": {"role": role, "content": content}})


def test_session_size_reads_tool_results_under_message(tmp_path: Path) -> None:
    """Tool results are read from message.content.

    A reader of top-level content measured 0 bytes on a real 7.2 MB session.
    """
    session = tmp_path / "s.jsonl"
    session.write_text(
        _transcript_entry("user", [{"type": "tool_result", "content": "x" * 1000}])
        + "\n"
    )
    assert get_session_output_size(session) >= 1000


def test_session_size_measures_the_recent_end_of_a_long_session(
    tmp_path: Path,
) -> None:
    """The read budget covers the tail of the session.

    Early outputs are the ones compaction already dropped, and the warning
    is about what is in context now.
    """
    session = tmp_path / "s.jsonl"
    old = _transcript_entry("user", [{"type": "tool_result", "content": "o" * 900}])
    recent = _transcript_entry("user", [{"type": "tool_result", "content": "r" * 5000}])
    session.write_text("\n".join([old] * 800 + [recent]) + "\n")
    assert get_session_output_size(session, max_bytes=20_000) >= 5000


class TestFileDumpHint:
    """Scenario: a whole-file dump through Bash points once at Read.

    Session 9c69433b read files with ``sed -n 1,130p`` and ``cat`` 557
    times and used Read 3 times. The dumps stayed in the prefix every later
    turn re-read.
    """

    @staticmethod
    def _run(
        monkeypatch: pytest.MonkeyPatch, command: str, lines: int, session: str = "s"
    ) -> list[str]:
        hook_input = json.dumps(
            {
                "tool_name": "Bash",
                "session_id": session,
                "tool_input": {"command": command},
                "tool_response": {"stdout": "x\n" * lines},
            }
        )
        monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
        monkeypatch.setattr(
            summarizer, "resolve_session_file", lambda _transcript=None: None
        )
        captured: list[str] = []
        monkeypatch.setattr("builtins.print", captured.append)
        assert main() == 0
        return captured

    @pytest.fixture(autouse=True)
    def _private_state(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("CONSERVE_STATE_DIR", str(tmp_path))

    @pytest.mark.unit
    def test_a_long_sed_range_gets_the_hint_once(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A 130-line range points at Read, then stays quiet for that file."""
        command = "cd /r && sed -n 1,130p src/oracle/daemon.py"

        first = self._run(monkeypatch, command, 130)
        again = self._run(monkeypatch, command, 130)

        assert len(first) == 1
        context = json.loads(first[0])["hookSpecificOutput"]["additionalContext"]
        assert "src/oracle/daemon.py" in context
        assert "offset" in context
        assert again == []

    @pytest.mark.unit
    def test_cat_of_a_file_gets_the_hint(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A long cat of one file points at Read."""
        assert self._run(monkeypatch, "cat tests/test_tasks_manager.py", 120)

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("command", "lines"),
        [
            ("sed -n 110,145p graph.py", 36),
            ("cat big.py", 40),
            ("sed -i 's/a/b/' x.py", 100),
            ("uv run pytest -q", 300),
            ("cat a.py b.py", 200),
        ],
    )
    def test_targeted_or_non_dump_commands_stay_quiet(
        self, monkeypatch: pytest.MonkeyPatch, command: str, lines: int
    ) -> None:
        """Short ranges, short output, edits, runners and multi-file cats pass."""
        assert self._run(monkeypatch, command, lines) == []
