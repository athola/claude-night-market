"""Phase 4: Knowledge Queue Promotion Check module.

Scans the two places memory-palace leaves work for a person to review:
web captures in ``data/staging/*.md`` and research-session stubs in
``data/research-queue/*.yaml``. Both carry ``status: "pending_review"``
in frontmatter until someone reviews them.
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

# Statuses memory-palace gives a capture nobody has reviewed yet.
_PENDING = frozenset({"pending", "pending_review"})

# memory-palace's render_frontmatter writes every string JSON-quoted
# (``status: "pending_review"``). Older captures are bare.
_STATUS = re.compile(r"^status:\s*[\"']?(\w+)", re.IGNORECASE | re.MULTILINE)
_PRIORITY = re.compile(r"^priority:\s*[\"']?(\w+)", re.IGNORECASE | re.MULTILINE)
_TOPIC = re.compile(r"^topic:\s*(.+)$", re.MULTILINE)

# memory-palace's research_queue hook writes stubs here, beside staging/.
RESEARCH_QUEUE_DIR_NAME = "research-queue"

# (directory attribute, glob, kind) for each source the check reads.
_SOURCES = (
    ("queue_dir", "*.md", "capture"),
    ("research_dir", "*.yaml", "research-session"),
)


def _palace_staging_dir() -> Path:
    """Where memory-palace stages captures, mirroring its ``persistent_root``.

    sanctum cannot import memory-palace (ADR-0001), so the two lookups it
    makes are repeated here: the relocation variable, then the per-plugin
    data directory Claude Code provisions. Captures stopped going to
    ``~/.claude/memory-palace/queue`` when memory-palace moved its data
    root (#661), which left this check reading a directory nothing wrote.
    The current marketplace name is read first, because a migrated install
    keeps its old directory. Otherwise it is the first in sorted order.
    """
    relocated = os.environ.get("MEMORY_PALACE_DATA_DIR")
    if relocated:
        return Path(relocated) / "data" / "staging"
    data = Path.home() / ".claude" / "plugins" / "data"
    current = data / "memory-palace-night-market-flow"
    others = sorted(data.glob("memory-palace-*"))
    root = current if current.is_dir() or not others else others[0]
    return root / "data" / "staging"


def _topic(content: str) -> str | None:
    """Return the stub's topic, unquoted. render_frontmatter JSON-quotes strings."""
    match = _TOPIC.search(content)
    if not match:
        return None
    raw = match.group(1).strip()
    try:
        value = json.loads(raw)
    except ValueError:
        return raw
    return value if isinstance(value, str) else raw


class KnowledgeQueueChecker:
    """Check memory-palace's staging and research queues for pending items."""

    def __init__(self, queue_dir: Path | None = None, research_dir: Path | None = None):
        """Initialize with optional custom staging and research-queue dirs.

        Without *research_dir*, the research queue is the ``research-queue``
        directory beside the staging directory, which is where memory-palace
        puts it.
        """
        self.queue_dir = queue_dir or _palace_staging_dir()
        self._research_dir = research_dir

    @property
    def research_dir(self) -> Path:
        """Where research-session stubs are read from."""
        return self._research_dir or self.queue_dir.parent / RESEARCH_QUEUE_DIR_NAME

    def directories(self) -> list[Path]:
        """Every directory this check reads, staging first."""
        return [getattr(self, attr) for attr, _glob, _kind in _SOURCES]

    def check_queue(self) -> list[dict[str, Any]]:
        """Scan both queues for pending items.

        Returns:
            Pending items sorted by priority and age. Each has ``file``,
            ``kind`` (``capture`` or ``research-session``), ``priority``,
            ``age_days``, and ``topic`` when the stub names one.

        """
        queue_items: list[dict[str, Any]] = []

        for attr, pattern, kind in _SOURCES:
            directory: Path = getattr(self, attr)
            if not directory.is_dir():
                continue
            for item_file in directory.glob(pattern):
                item = self._read_item(item_file, kind)
                if item is not None:
                    queue_items.append(item)

        priority_order = {"high": 0, "medium": 1, "low": 2}
        queue_items.sort(
            key=lambda x: (priority_order.get(x["priority"], 1), -x["age_days"])
        )
        return queue_items

    @staticmethod
    def _read_item(item_file: Path, kind: str) -> dict[str, Any] | None:
        try:
            content = item_file.read_text(encoding="utf-8")
            stat = item_file.stat()
        except OSError:
            return None

        status_match = _STATUS.search(content)
        status = status_match.group(1) if status_match else "pending"
        if status.lower() not in _PENDING:
            return None

        priority_match = _PRIORITY.search(content)
        # Elapsed seconds, not local wall-clock datetimes: across a
        # DST change the naive difference is an hour short, and a
        # file exactly 3 days old read as 2 (2026-11-03).
        item: dict[str, Any] = {
            "file": item_file.name,
            "kind": kind,
            "priority": priority_match.group(1) if priority_match else "medium",
            "age_days": int((time.time() - stat.st_mtime) // 86400),
        }
        topic = _topic(content)
        if topic:
            item["topic"] = topic
        return item
