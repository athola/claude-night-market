"""The task ledger records the whole lifecycle, and the Stop hook reads it.

The tracker used to record creation only, and nothing read the ledger. These
tests pin the two halves that make it useful: completion closes a task, and a
turn that ends with tasks still open, without touching the task list, says so
once.
"""

from __future__ import annotations

import json
import sys
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest

HOOKS_DIR = Path(__file__).resolve().parents[3] / "hooks"
sys.path.insert(0, str(HOOKS_DIR))

import task_created_tracker as ledger
import verify_workflow_complete as stop_hook

SESSION = "sess-1"


def _feed(payload: dict, state_dir: Path) -> None:
    with (
        patch("sys.stdin", StringIO(json.dumps(payload))),
        patch("sys.stderr", StringIO()),
        patch.object(ledger, "STATE_DIR", state_dir),
        pytest.raises(SystemExit),
    ):
        ledger.main()


def _create(task_id: str, subject: str, state_dir: Path) -> None:
    _feed(
        {
            "session_id": SESSION,
            "hook_event_name": "PostToolUse",
            "tool_name": "TaskCreate",
            "tool_input": {"subject": subject},
            "tool_response": f"Task #{task_id} created successfully: {subject}",
        },
        state_dir,
    )


def _update(task_id: str, status: str, state_dir: Path) -> None:
    _feed(
        {
            "session_id": SESSION,
            "hook_event_name": "PostToolUse",
            "tool_name": "TaskUpdate",
            "tool_input": {"taskId": task_id, "status": status},
            "tool_response": "Updated",
        },
        state_dir,
    )


class TestLifecycle:
    """Given tasks created in a session, the ledger tracks which stay open."""

    def test_task_completed_event_closes_the_task(self, tmp_path: Path) -> None:
        _create("1", "Write tests", tmp_path)
        _create("2", "Update docs", tmp_path)
        _feed(
            {
                "session_id": SESSION,
                "hook_event_name": "TaskCompleted",
                "task_id": "1",
                "task_subject": "Write tests",
            },
            tmp_path,
        )
        assert ledger.open_tasks(SESSION, tmp_path) == [("2", "Update docs")]

    @pytest.mark.parametrize("status", ["completed", "deleted"])
    def test_task_update_to_a_final_status_closes_it(
        self, tmp_path: Path, status: str
    ) -> None:
        _create("1", "Write tests", tmp_path)
        _update("1", status, tmp_path)
        assert ledger.open_tasks(SESSION, tmp_path) == []

    def test_task_update_to_in_progress_keeps_it_open(self, tmp_path: Path) -> None:
        _create("1", "Write tests", tmp_path)
        _update("1", "in_progress", tmp_path)
        assert ledger.open_tasks(SESSION, tmp_path) == [("1", "Write tests")]

    def test_task_created_event_shape_is_recorded(self, tmp_path: Path) -> None:
        _feed(
            {
                "session_id": SESSION,
                "hook_event_name": "TaskCreated",
                "task_id": "7",
                "task_subject": "Ship it",
                "task_description": "Cut the release",
            },
            tmp_path,
        )
        assert ledger.open_tasks(SESSION, tmp_path) == [("7", "Ship it")]

    def test_a_task_recorded_by_both_events_is_listed_once(
        self, tmp_path: Path
    ) -> None:
        _create("3", "Refactor", tmp_path)
        _feed(
            {
                "session_id": SESSION,
                "hook_event_name": "TaskCreated",
                "task_id": "3",
                "task_subject": "Refactor",
            },
            tmp_path,
        )
        assert ledger.open_tasks(SESSION, tmp_path) == [("3", "Refactor")]

    def test_no_ledger_means_no_open_tasks(self, tmp_path: Path) -> None:
        assert ledger.open_tasks(SESSION, tmp_path) == []


def _transcript(tmp_path: Path, tool_names: list[str]) -> Path:
    rows = [{"type": "user", "message": {"content": "do the thing"}}]
    rows.append(
        {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "name": name, "input": {}}
                    for name in tool_names
                ]
                + [{"type": "text", "text": "done"}]
            },
        }
    )
    path = tmp_path / "transcript.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return path


def _stop(tmp_path: Path, transcript: Path) -> str:
    out = StringIO()
    payload = {"session_id": SESSION, "transcript_path": str(transcript)}
    with (
        patch("sys.stdin", StringIO(json.dumps(payload))),
        patch("sys.stdout", out),
        patch.object(ledger, "STATE_DIR", tmp_path),
        pytest.raises(SystemExit),
    ):
        stop_hook.main()
    return out.getvalue()


class TestStopHookReadsTheLedger:
    """Given open tasks at the end of a turn, the Stop hook names them once."""

    def test_open_tasks_are_named_when_the_turn_left_them(self, tmp_path: Path) -> None:
        _create("1", "Write tests", tmp_path)
        _create("2", "Update docs", tmp_path)
        out = _stop(tmp_path, _transcript(tmp_path, ["Read"]))
        message = json.loads(out)["systemMessage"]
        assert "2 tasks" in message
        assert "#1 Write tests" in message
        assert "#2 Update docs" in message

    def test_the_same_open_set_is_named_only_once(self, tmp_path: Path) -> None:
        _create("1", "Write tests", tmp_path)
        transcript = _transcript(tmp_path, ["Read"])
        assert _stop(tmp_path, transcript)
        assert _stop(tmp_path, transcript) == ""

    def test_a_changed_open_set_is_named_again(self, tmp_path: Path) -> None:
        _create("1", "Write tests", tmp_path)
        transcript = _transcript(tmp_path, ["Read"])
        assert _stop(tmp_path, transcript)
        _create("2", "Update docs", tmp_path)
        assert "#2 Update docs" in _stop(tmp_path, transcript)

    def test_a_turn_that_touched_the_task_list_is_left_alone(
        self, tmp_path: Path
    ) -> None:
        _create("1", "Write tests", tmp_path)
        assert _stop(tmp_path, _transcript(tmp_path, ["TaskUpdate"])) == ""

    def test_no_open_tasks_means_no_message(self, tmp_path: Path) -> None:
        _create("1", "Write tests", tmp_path)
        _update("1", "completed", tmp_path)
        assert _stop(tmp_path, _transcript(tmp_path, ["Read"])) == ""

    def test_untested_edits_and_open_tasks_share_one_message(
        self, tmp_path: Path
    ) -> None:
        _create("1", "Write tests", tmp_path)
        rows = [
            {"type": "user", "message": {"content": "go"}},
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "name": "Edit",
                            "input": {"file_path": "src/app.py"},
                        }
                    ]
                },
            },
        ]
        transcript = tmp_path / "t.jsonl"
        transcript.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        message = json.loads(_stop(tmp_path, transcript))["systemMessage"]
        assert "ran no tests" in message
        assert "#1 Write tests" in message
