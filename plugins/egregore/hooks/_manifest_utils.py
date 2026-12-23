"""Shared manifest utilities for egregore hooks.

IMPORTANT: Must use Python 3.9 compatible syntax.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# Hooks import helpers kept in scripts/, as pytest does through
# pythonpath. Every hook imports this module first, so the path is set
# before those imports run.
SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def consume_stdin() -> None:
    """Consume and discard stdin JSON payload."""
    try:
        json.load(sys.stdin)
    except ValueError:
        pass


def read_stdin_payload() -> dict:
    """Read the hook payload from stdin.

    Returns an empty dict when stdin holds nothing parseable, so a
    caller can read optional fields without gating on the shape of
    the payload.
    """
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def load_manifest_data(manifest_path: Path) -> dict | None:
    """Load and parse manifest JSON, returning None on failure."""
    try:
        data = json.loads(manifest_path.read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def find_manifest() -> Path:
    """Find manifest.json walking up from CWD."""
    cwd = Path(os.getcwd())
    for directory in [cwd] + list(cwd.parents):
        candidate = directory / ".egregore" / "manifest.json"
        if candidate.exists():
            return candidate
    return cwd / ".egregore" / "manifest.json"


def get_items(data: dict) -> list:
    """Get work items from manifest, supporting both key names."""
    items = data.get("work_items") or data.get("items") or []
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


# Statuses that indicate remaining work
ACTIVE_STATUSES = ("active", "paused", "pending")


def has_active_work(manifest_path: Path) -> bool:
    """Check if manifest has unfinished work items."""
    data = load_manifest_data(manifest_path)
    if data is None:
        return False
    return any(item.get("status") in ACTIVE_STATUSES for item in get_items(data))


def in_judge_mode() -> bool:
    """Report whether this session is the judge claude_babysitter starts.

    The judge runs in the same tree as the orchestrator, so without this
    check the hooks treat it as the orchestrator and steer it back into
    the loop.
    """
    return os.environ.get("EGREGORE_BABYSITTER_MODE") == "true"
