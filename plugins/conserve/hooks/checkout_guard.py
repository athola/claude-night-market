#!/usr/bin/env python3
"""PreToolUse hook: name a tool call that works in a different git checkout.

Commands, skills and rules load from the checkout a session starts in.
A session that edits another checkout of the same repository, such as a
worktree, reads that guidance from the wrong tree. In session 9c69433b
this sent the session to a skill path that did not exist in the tree it
was editing.

The hook compares the session's git root with the root of the file an
Edit or Write targets, or of a Bash command's leading ``cd``. When they
differ it adds one note, once per foreign root per session. It never
blocks, and it reads only the filesystem, never git.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from shared.band_state import announce_on_rise

_LEADING_CD = re.compile(r"^\s*cd\s+(?P<path>/[^\s;&|]+)\s*(?:&&|;)")


def git_root(path: Path) -> Path | None:
    """Return the nearest directory at or above ``path`` holding ``.git``.

    A worktree's ``.git`` is a file and a repository's a directory, so
    either counts.
    """
    for candidate in (path, *path.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def _target(tool_name: str, tool_input: dict[str, Any]) -> Path | None:
    """Return where this call works, when it names an absolute location."""
    if tool_name in ("Edit", "Write", "MultiEdit"):
        file_path = str(tool_input.get("file_path", ""))
        return Path(file_path) if file_path.startswith("/") else None
    if tool_name == "Bash":
        match = _LEADING_CD.match(str(tool_input.get("command", "")))
        return Path(match.group("path")) if match else None
    return None


def note_for(hook_input: dict[str, Any]) -> str | None:
    """Return the note for a call into another checkout, once per root."""
    tool_input = hook_input.get("tool_input")
    cwd = hook_input.get("cwd")
    session_id = hook_input.get("session_id")
    if not isinstance(tool_input, dict) or not cwd or not session_id:
        return None
    target = _target(str(hook_input.get("tool_name", "")), tool_input)
    if target is None:
        return None
    session_root = git_root(Path(str(cwd)))
    target_root = git_root(target)
    if session_root is None or target_root is None or session_root == target_root:
        return None
    if not announce_on_rise("checkout", f"{session_id}:{target_root}", 1):
        return None
    return (
        f"This call works in {target_root}, a different git checkout from the "
        f"session's {session_root}. Commands, skills and rules in this session "
        f"were loaded from {session_root}. Where they name files, read the "
        f"versions under {target_root} rather than assuming the trees match."
    )


def main() -> int:
    """Run the hook. Any input it cannot use produces no output."""
    try:
        hook_input = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    if not isinstance(hook_input, dict):
        return 0
    note = note_for(hook_input)
    if note:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "additionalContext": note,
                    }
                }
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
