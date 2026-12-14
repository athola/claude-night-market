"""Resolve the active Claude session JSONL file.

Used by multiple conserve hooks (`tool_output_summarizer`,
`pre_compact_preserve`); previously inlined in each (D-05).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

__all__ = [
    "claude_config_dir",
    "current_session_id",
    "payload_transcript",
    "project_dir_name",
    "resolve_session_file",
]


def project_dir_name(cwd: Path) -> str:
    """Return the ``~/.claude/projects`` directory name Claude Code uses.

    Claude Code maps every non-alphanumeric character to "-", path
    separators included: "/Users/a.b/my_repo" is "-Users-a-b-my-repo".
    """
    name = re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
    return name if name.startswith("-") else "-" + name


def current_session_id() -> str:
    """Return the session id Claude Code exports to hook subprocesses.

    Claude Code sets ``CLAUDE_CODE_SESSION_ID``, which matches the
    payload's ``session_id``. Nothing sets ``CLAUDE_SESSION_ID``. It stays
    as a fallback for callers that export it by hand.
    """
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get(
        "CLAUDE_SESSION_ID", ""
    )


def payload_transcript(transcript_path: object) -> Path | None:
    """Return the transcript the hook payload names, when that file exists.

    Claude Code and Cursor both put ``transcript_path`` in every hook
    payload. It names this session's transcript exactly, where the
    cwd-and-session-id search below can only guess, and it works for a
    transcript kept outside ``~/.claude/projects``. Cursor documents the
    field as ``string | null``, so anything else is ignored.
    """
    if not isinstance(transcript_path, str) or not transcript_path:
        return None
    given = Path(transcript_path)
    return given if given.is_file() else None


def claude_config_dir() -> Path:
    """Return where Claude Code keeps its transcripts.

    Claude Code relocates ``~/.claude`` with ``CLAUDE_CONFIG_DIR``
    (https://code.claude.com/docs/en/env-vars). ``CLAUDE_HOME`` is this
    repository's own override and comes second.
    """
    for name in ("CLAUDE_CONFIG_DIR", "CLAUDE_HOME"):
        value = os.environ.get(name)
        if value:
            return Path(value)
    return Path.home() / ".claude"


def resolve_session_file(transcript_path: object = None) -> Path | None:
    """Find the current session's JSONL file, preferring the payload's."""
    given = payload_transcript(transcript_path)
    if given is not None:
        return given
    claude_dir = claude_config_dir()
    claude_projects = claude_dir / "projects"

    if not claude_projects.exists():
        return None

    # Try to find project directory from CWD
    cwd = Path.cwd()
    project_dir = claude_projects / project_dir_name(cwd)
    if not project_dir.exists():
        # Fallback: list all project dirs and use most recent
        project_dirs = sorted(
            claude_projects.iterdir(),
            key=lambda p: p.stat().st_mtime if p.is_dir() else 0,
            reverse=True,
        )
        if project_dirs:
            project_dir = project_dirs[0]
        else:
            return None

    # Find the current session file
    session_id = current_session_id()
    jsonl_files = list(project_dir.glob("*.jsonl"))

    if not jsonl_files:
        return None

    if session_id:
        for f in jsonl_files:
            if f.stem == session_id:
                return f

    # Fallback to most recent
    return max(jsonl_files, key=lambda f: f.stat().st_mtime)
