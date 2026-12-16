"""Shared utilities for tome hooks."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def _mtime(path: Path) -> float:
    """Return *path*'s mtime, or -inf when it vanished since the glob."""
    try:
        return path.stat().st_mtime
    except OSError:
        return float("-inf")


def load_active_session(tome_dir: Path) -> tuple[str, int] | None:
    """Return (topic, finding_count) for the most recent active session, or None.

    Sessions are read newest first, and a completed or corrupt file is
    passed over, so it cannot hide an older session that is still active.
    """
    if not tome_dir.exists():
        return None
    for session in sorted(tome_dir.glob("*.json"), key=_mtime, reverse=True):
        try:
            data = json.loads(session.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            # ValueError covers JSONDecodeError and UnicodeDecodeError.
            print(f"tome: corrupt session file {session}: {exc}", file=sys.stderr)
            continue
        if not isinstance(data, dict):
            print(f"tome: session file {session} is not an object", file=sys.stderr)
            continue
        if data.get("status") == "active":
            return data.get("topic", "unknown"), len(data.get("findings") or [])
    return None
