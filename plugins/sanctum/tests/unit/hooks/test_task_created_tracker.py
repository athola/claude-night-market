# ruff: noqa: D101,D102,D103,D205,D212,PLR2004,E501,E402,I001
"""Tests for task_created_tracker hook: in-process coverage.

Tests TaskCreated event handling: JSON parsing from stdin,
ledger file creation, description truncation, and error resilience.
All tests call hook functions directly for branch coverage.
"""

from __future__ import annotations

import json
import os
import sys
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest

# Add hooks directory to path for import
HOOKS_DIR = Path(__file__).resolve().parents[3] / "hooks"
sys.path.insert(0, str(HOOKS_DIR))

from task_created_tracker import main


# ============================================================================
# main(): task tracking
# ============================================================================


class TestMainTaskTracking:
    """Feature: main() records created tasks to a session ledger."""

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_writes_task_to_ledger(self, tmp_path) -> None:
        """
        Given a TaskCreated event with task_id and description,
        When main() processes it,
        Then it should write a JSONL entry to the session ledger.
        """
        state_dir = tmp_path / "state"
        input_data = json.dumps(
            {
                "task_id": "task-42",
                "description": "Implement feature X",
            }
        )
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
            patch("task_created_tracker.STATE_DIR", state_dir),
            patch.dict(
                "os.environ",
                {"CLAUDE_SESSION_ID": "sess-abc"},
            ),
        ):
            try:
                main()
            except SystemExit:
                pass

        ledger = state_dir / "tasks_sess-abc.jsonl"
        assert ledger.exists()
        entry = json.loads(ledger.read_text().strip())
        assert entry["event"] == "created"
        assert entry["task_id"] == "task-42"
        assert entry["description"] == "Implement feature X"

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_appends_multiple_tasks(self, tmp_path) -> None:
        """
        Given two TaskCreated events,
        When main() processes each,
        Then the ledger should contain two JSONL lines.
        """
        state_dir = tmp_path / "state"
        for task_id in ("task-1", "task-2"):
            input_data = json.dumps(
                {
                    "task_id": task_id,
                    "description": f"Task {task_id}",
                }
            )
            with (
                patch("sys.stdin", StringIO(input_data)),
                patch("sys.stdout", StringIO()),
                patch("sys.stderr", StringIO()),
                patch("task_created_tracker.STATE_DIR", state_dir),
                patch.dict(
                    "os.environ",
                    {"CLAUDE_SESSION_ID": "sess-xyz"},
                ),
            ):
                try:
                    main()
                except SystemExit:
                    pass

        ledger = state_dir / "tasks_sess-xyz.jsonl"
        lines = ledger.read_text().strip().split("\n")
        assert len(lines) == 2
        assert json.loads(lines[0])["task_id"] == "task-1"
        assert json.loads(lines[1])["task_id"] == "task-2"

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_logs_task_to_stderr(self, tmp_path) -> None:
        """
        Given a TaskCreated event,
        When main() processes it,
        Then it should log the task info to stderr.
        """
        input_data = json.dumps(
            {
                "task_id": "task-99",
                "description": "Build the widget",
            }
        )
        captured_stderr = StringIO()
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", captured_stderr),
            patch(
                "task_created_tracker.STATE_DIR",
                tmp_path / "state",
            ),
        ):
            try:
                main()
            except SystemExit:
                pass

        stderr_output = captured_stderr.getvalue()
        assert "[TaskCreated]" in stderr_output
        assert "task-99" in stderr_output
        assert "Build the widget" in stderr_output


# ============================================================================
# main(): description truncation
# ============================================================================


class TestMainDescriptionTruncation:
    """Feature: main() truncates long descriptions to prevent bloat."""

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_truncates_description_at_200_chars_in_ledger(self, tmp_path) -> None:
        """
        Given a TaskCreated event with a 300-char description,
        When main() writes to the ledger,
        Then the stored description should be at most 200 chars.
        """
        state_dir = tmp_path / "state"
        long_desc = "A" * 300
        input_data = json.dumps(
            {
                "task_id": "task-long",
                "description": long_desc,
            }
        )
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
            patch("task_created_tracker.STATE_DIR", state_dir),
            patch.dict(
                "os.environ",
                {"CLAUDE_SESSION_ID": "sess-trunc"},
            ),
        ):
            try:
                main()
            except SystemExit:
                pass

        ledger = state_dir / "tasks_sess-trunc.jsonl"
        entry = json.loads(ledger.read_text().strip())
        assert len(entry["description"]) == 200

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_truncates_description_at_80_chars_in_stderr(self, tmp_path) -> None:
        """
        Given a TaskCreated event with a 150-char description,
        When main() logs to stderr,
        Then the stderr message should truncate at 80 chars.
        """
        long_desc = "B" * 150
        input_data = json.dumps(
            {
                "task_id": "task-stderr",
                "description": long_desc,
            }
        )
        captured_stderr = StringIO()
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", captured_stderr),
            patch(
                "task_created_tracker.STATE_DIR",
                tmp_path / "state",
            ),
        ):
            try:
                main()
            except SystemExit:
                pass

        stderr_output = captured_stderr.getvalue()
        # The full 150-char description should NOT appear in stderr
        assert long_desc not in stderr_output
        # But the first 80 chars should
        assert long_desc[:80] in stderr_output


# ============================================================================
# main(): empty/missing task_id
# ============================================================================


class TestMainEmptyTaskId:
    """Feature: main() skips tasks with no task_id."""

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_empty_task_id_exits_0_no_ledger(self, tmp_path) -> None:
        """
        Given a TaskCreated event with empty task_id,
        When main() processes it,
        Then it should exit 0 without creating a ledger.
        """
        state_dir = tmp_path / "state"
        input_data = json.dumps(
            {
                "task_id": "",
                "description": "orphan task",
            }
        )
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
            patch("task_created_tracker.STATE_DIR", state_dir),
        ):
            try:
                main()
                code = 0
            except SystemExit as e:
                code = e.code if e.code is not None else 0

        assert code == 0
        # No ledger file should be created
        assert not state_dir.exists() or not list(state_dir.iterdir())

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_missing_task_id_key_exits_0(self, tmp_path) -> None:
        """
        Given a TaskCreated event without task_id key,
        When main() processes it,
        Then it should exit 0 without creating a ledger.
        """
        state_dir = tmp_path / "state"
        input_data = json.dumps({"description": "no id"})
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
            patch("task_created_tracker.STATE_DIR", state_dir),
        ):
            try:
                main()
                code = 0
            except SystemExit as e:
                code = e.code if e.code is not None else 0

        assert code == 0


# ============================================================================
# main(): PostToolUse payload (current Claude Code event shape)
# ============================================================================


class TestMainPostToolUsePayload:
    """Feature: main() handles PostToolUse-shaped payloads for the
    TaskCreate tool. The legacy ``TaskCreated`` event never fires in
    Claude Code v2.1.89+, so the hook must read ``tool_input`` and
    parse the task id from ``tool_response``.
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_writes_task_from_post_tool_use_payload(self, tmp_path) -> None:
        """
        Given a PostToolUse payload for TaskCreate with subject,
        description, activeForm and a tool_response of the shape
        "Task #N created successfully: <subject>",
        When main() processes it,
        Then it should write a JSONL entry whose task_id is the
        integer N and whose description is tool_input.description.
        """
        state_dir = tmp_path / "state"
        input_data = json.dumps(
            {
                "hook_event_name": "PostToolUse",
                "tool_name": "TaskCreate",
                "tool_input": {
                    "subject": "Mission scaffold + state files",
                    "description": "Create .attune/mission-state.json scaffold",
                    "activeForm": "Setting up mission state",
                },
                "tool_response": (
                    "Task #1 created successfully: Mission scaffold + state files"
                ),
            }
        )
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
            patch("task_created_tracker.STATE_DIR", state_dir),
            patch.dict(
                "os.environ",
                {"CLAUDE_SESSION_ID": "sess-ptu"},
            ),
        ):
            try:
                main()
            except SystemExit:
                pass

        ledger = state_dir / "tasks_sess-ptu.jsonl"
        assert ledger.exists(), "ledger file should be created"
        entry = json.loads(ledger.read_text().strip())
        assert entry["event"] == "created"
        assert entry["task_id"] == "1"
        assert entry["description"] == ("Create .attune/mission-state.json scaffold")

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_falls_back_to_subject_when_description_missing(self, tmp_path) -> None:
        """
        Given a PostToolUse payload where tool_input has subject
        but no description,
        When main() processes it,
        Then the ledger description should fall back to subject.
        """
        state_dir = tmp_path / "state"
        input_data = json.dumps(
            {
                "hook_event_name": "PostToolUse",
                "tool_name": "TaskCreate",
                "tool_input": {
                    "subject": "Short title only",
                    "activeForm": "Doing it",
                },
                "tool_response": "Task #7 created successfully: Short title only",
            }
        )
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
            patch("task_created_tracker.STATE_DIR", state_dir),
            patch.dict(
                "os.environ",
                {"CLAUDE_SESSION_ID": "sess-fallback"},
            ),
        ):
            try:
                main()
            except SystemExit:
                pass

        ledger = state_dir / "tasks_sess-fallback.jsonl"
        entry = json.loads(ledger.read_text().strip())
        assert entry["task_id"] == "7"
        assert entry["description"] == "Short title only"

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_skips_when_post_tool_use_is_not_taskcreate(self, tmp_path) -> None:
        """
        Given a PostToolUse payload for a different tool (e.g. Bash),
        When main() processes it,
        Then no ledger entry should be written.
        """
        state_dir = tmp_path / "state"
        input_data = json.dumps(
            {
                "hook_event_name": "PostToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "ls"},
                "tool_response": "files listed",
            }
        )
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
            patch("task_created_tracker.STATE_DIR", state_dir),
            patch.dict(
                "os.environ",
                {"CLAUDE_SESSION_ID": "sess-other"},
            ),
        ):
            try:
                main()
            except SystemExit:
                pass

        # No ledger should be created for non-TaskCreate tools.
        assert not state_dir.exists() or not list(state_dir.iterdir())

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_skips_when_taskcreate_response_unparseable(self, tmp_path) -> None:
        """
        Given a TaskCreate PostToolUse with no parseable task id in
        the response and no usable description fields,
        When main() processes it,
        Then it must not pollute the ledger with empty entries.
        """
        state_dir = tmp_path / "state"
        input_data = json.dumps(
            {
                "hook_event_name": "PostToolUse",
                "tool_name": "TaskCreate",
                "tool_input": {},
                "tool_response": "Something opaque",
            }
        )
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
            patch("task_created_tracker.STATE_DIR", state_dir),
            patch.dict(
                "os.environ",
                {"CLAUDE_SESSION_ID": "sess-empty"},
            ),
        ):
            try:
                main()
            except SystemExit:
                pass

        # No ledger should be created when both id and description
        # are unrecoverable: prevents the pollution that produced
        # the 394-entry tasks_unknown.jsonl regression.
        assert not state_dir.exists() or not list(state_dir.iterdir())


# ============================================================================
# main(): error handling
# ============================================================================


class TestMainErrorHandling:
    """Feature: main() handles malformed input gracefully."""

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_invalid_json_exits_0(self) -> None:
        """Given invalid JSON on stdin, main() exits with code 0."""
        with (
            patch("sys.stdin", StringIO("not json")),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
        ):
            try:
                main()
                code = 0
            except SystemExit as e:
                code = e.code if e.code is not None else 0

        assert code == 0

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_empty_stdin_exits_0(self) -> None:
        """Given empty stdin, main() exits with code 0."""
        with (
            patch("sys.stdin", StringIO("")),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
        ):
            try:
                main()
                code = 0
            except SystemExit as e:
                code = e.code if e.code is not None else 0

        assert code == 0

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_state_dir_write_failure_does_not_crash(self) -> None:
        """
        Given a non-writable state directory,
        When main() tries to write the ledger,
        Then it should still exit 0 (tracking is non-critical).
        """
        input_data = json.dumps(
            {
                "task_id": "task-fail",
                "description": "should not crash",
            }
        )
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
            patch(
                "task_created_tracker.STATE_DIR",
                Path("/nonexistent/impossible/path"),
            ),
        ):
            try:
                main()
                code = 0
            except SystemExit as e:
                code = e.code if e.code is not None else 0

        assert code == 0


class TestSessionIdFromPayload:
    """Feature: the ledger is per session even when no env var is exported."""

    @pytest.mark.unit
    def test_ledger_named_after_payload_session_id_when_env_unset(
        self, tmp_path
    ) -> None:
        """
        Given a TaskCreated payload carrying session_id and no CLAUDE_SESSION_ID,
        When main() processes it,
        Then the ledger is tasks_<session_id>.jsonl, not tasks_unknown.jsonl.
        """
        state_dir = tmp_path / "state"
        input_data = json.dumps(
            {"task_id": "7", "description": "Do it", "session_id": "sess-from-payload"}
        )
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_SESSION_ID"}
        with (
            patch("sys.stdin", StringIO(input_data)),
            patch("sys.stdout", StringIO()),
            patch("sys.stderr", StringIO()),
            patch("task_created_tracker.STATE_DIR", state_dir),
            patch.dict("os.environ", env, clear=True),
            pytest.raises(SystemExit) as exc,
        ):
            main()

        assert exc.value.code == 0
        assert (state_dir / "tasks_sess-from-payload.jsonl").exists()


class TestNonObjectPayload:
    @pytest.mark.unit
    def test_json_array_payload_exits_0_without_a_ledger(self, tmp_path) -> None:
        """Given valid JSON that is not an object, main() exits 0 and writes nothing."""
        with (
            patch("sys.stdin", StringIO('["task"]')),
            patch("sys.stderr", StringIO()) as err,
            patch("task_created_tracker.STATE_DIR", tmp_path / "state"),
            patch.dict(os.environ, {"CLAUDE_SESSION_ID": "sess-arr"}),
            pytest.raises(SystemExit) as exc,
        ):
            main()

        assert exc.value.code == 0
        assert err.getvalue() == ""
        assert not (tmp_path / "state").exists()


class TestPostToolUseResponseShapes:
    """Feature: the task id is recovered whether the response is text or JSON.

    The runtime sends ``tool_response`` as a dict or a str. Reading only the
    str form dropped every TaskCreate that arrived as a dict.
    """

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "response",
        [
            "Task #7 created successfully: x",
            {"task": {"id": "7", "subject": "x"}},
            {"id": 7},
            {"message": "Task #7 created successfully: x"},
        ],
    )
    def test_task_id_is_read_from_each_response_shape(self, response) -> None:
        from task_created_tracker import _extract_from_post_tool_use

        task_id, description = _extract_from_post_tool_use(
            {"tool_input": {"subject": "x"}, "tool_response": response}
        )
        assert (task_id, description) == ("7", "x")

    @pytest.mark.unit
    def test_non_object_tool_input_does_not_crash(self) -> None:
        from task_created_tracker import _extract_from_post_tool_use

        assert _extract_from_post_tool_use(
            {"tool_input": "oops", "tool_response": "Task #3 created"}
        ) == ("3", "")
