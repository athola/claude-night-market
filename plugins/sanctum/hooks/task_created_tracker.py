#!/usr/bin/env python3
"""Keep a session ledger of task lifecycle events, and answer what is open.

Each line of ``.claude/state/tasks_<session>.jsonl`` records a task being
created, completed or deleted. ``open_tasks`` replays it, and the Stop hook
(``verify_workflow_complete.py``) uses that to name tasks a turn left open.

Accepted payloads:

* **PostToolUse for TaskCreate**: ``tool_input`` carries ``subject`` or
  ``description``, and ``tool_response`` reads
  ``"Task #N created successfully: <subject>"``.
* **PostToolUse for TaskUpdate**: ``tool_input`` carries ``taskId`` and
  ``status``. ``completed`` and ``deleted`` close the task.
* **TaskCreated** and **TaskCompleted** hook events: ``task_id`` and
  ``task_subject`` at the top level.
* The older top-level ``task_id`` and ``description`` shape, read as a
  creation.

A task reported by both its tool call and its hook event is recorded twice
and counted once.

None of these fire in a session without the Task tools, which since CLI
2.1.233 is the default on current models unless
``CLAUDE_CODE_ENABLE_TODO_TOOLS=1`` is set. An empty ledger there means
nothing was tracked, not that every task finished.

The hook never blocks: a payload it cannot read exits 0 without writing,
which keeps empty rows out of the ledger (394 of them once accumulated in
``tasks_unknown.jsonl``).
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

STATE_DIR = (
    Path(
        os.environ.get(
            "CLAUDE_PROJECT_DIR",
            os.environ.get("PWD", "."),
        )
    )
    / ".claude"
    / "state"
)

# Matches the integer id embedded in TaskCreate tool responses, e.g.
# "Task #1 created successfully: Mission scaffold + state files".
_TASK_ID_RE = re.compile(r"Task\s*#(\d+)\b")

# TaskUpdate statuses that end a task.
_FINAL_STATUSES = frozenset({"completed", "deleted"})


def _extract_from_post_tool_use(payload: dict) -> tuple[str, str]:
    """Return (task_id, description) for a PostToolUse TaskCreate event.

    Returns empty strings for either field that cannot be recovered.
    """
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    description = tool_input.get("description") or tool_input.get("subject") or ""
    return _response_task_id(payload.get("tool_response")), description


def _response_task_id(tool_response: object) -> str:
    """Recover the task id from a TaskCreate response, str or dict.

    The runtime sends either form. A dict carries the id as ``task.id`` or
    ``id``; failing that, its text is scanned like the str form.
    """
    if isinstance(tool_response, dict):
        task = tool_response.get("task")
        nested = task.get("id") if isinstance(task, dict) else None
        found = _task_id(nested if nested is not None else tool_response.get("id"))
        if found:
            return found
        tool_response = json.dumps(tool_response)
    if isinstance(tool_response, str):
        match = _TASK_ID_RE.search(tool_response)
        if match:
            return match.group(1)
    return ""


def _task_id(value: object) -> str:
    return str(value) if value not in (None, "") else ""


def _parse(payload: dict) -> tuple[str, str, str] | None:
    """Return (event, task_id, description), or None for anything else."""
    event_name = payload.get("hook_event_name")
    tool_name = payload.get("tool_name")
    if event_name == "PostToolUse" or tool_name is not None:
        if tool_name == "TaskCreate":
            task_id, description = _extract_from_post_tool_use(payload)
            return "created", task_id, description
        if tool_name == "TaskUpdate":
            tool_input = payload.get("tool_input")
            if not isinstance(tool_input, dict):
                tool_input = {}
            status = tool_input.get("status")
            if status not in _FINAL_STATUSES:
                return None
            task_id = _task_id(tool_input.get("taskId") or tool_input.get("task_id"))
            return status, task_id, ""
        return None
    task_id = _task_id(payload.get("task_id"))
    description = (
        payload.get("task_subject")
        or payload.get("task_description")
        or payload.get("description")
        or ""
    )
    if event_name == "TaskCompleted":
        return "completed", task_id, description
    return "created", task_id, description


def _session_key(payload: dict) -> str:
    # The payload carries the session id on every event; the env var is
    # not exported to hooks, which left every session on tasks_unknown.jsonl.
    raw = payload.get("session_id") or os.environ.get("CLAUDE_SESSION_ID") or "unknown"
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(raw))


def ledger_path(session_id: str, state_dir: Path | None = None) -> Path:
    """Return the ledger file for one session."""
    key = re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "unknown")
    return (state_dir or STATE_DIR) / f"tasks_{key}.jsonl"


def open_tasks(session_id: str, state_dir: Path | None = None) -> list[tuple[str, str]]:
    """Return (task_id, description) for each task still open, oldest first."""
    try:
        lines = ledger_path(session_id, state_dir).read_text().splitlines()
    except OSError:
        return []
    tasks: dict[str, str] = {}
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        task_id = str(entry.get("task_id", ""))
        if entry.get("event") == "created":
            tasks.setdefault(task_id, str(entry.get("description", "")))
        else:
            tasks.pop(task_id, None)
    return list(tasks.items())


def main() -> None:
    """Read a hook payload from stdin and append a ledger entry."""
    try:
        input_data = json.loads(sys.stdin.read())
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    if not isinstance(input_data, dict):
        sys.exit(0)

    parsed = _parse(input_data)
    # Without an id an entry cannot be matched to its completion later.
    if parsed is None or not parsed[1]:
        sys.exit(0)
    event, task_id, task_description = parsed

    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        ledger_file = STATE_DIR / f"tasks_{_session_key(input_data)}.jsonl"
        entry = {
            "event": event,
            "task_id": task_id,
            "description": task_description[:200],
        }
        with open(ledger_file, "a") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # Non-critical: never block the tool call.

    if event == "created":
        print(
            f"[TaskCreated] Tracking task {task_id}: {task_description[:80]}",
            file=sys.stderr,
        )

    sys.exit(0)


if __name__ == "__main__":
    main()
