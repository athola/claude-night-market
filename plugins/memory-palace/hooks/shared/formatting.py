"""Formatting utilities for cached knowledge entries."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

# Runs of hyphens long enough to imitate the wrapper's delimiter lines.
_DELIMITER_RUN = re.compile(r"-{3,}")


def _clean(text: str) -> str:
    """Neutralize external text before it sits inside the wrapper.

    Follows Skill(leyline:content-sanitization): a cached entry began as a
    web page, so its title and excerpt are external content even after a
    person reviewed the capture. Angle brackets are escaped, so no tag
    survives in any form, nested ones included. Each field collapses to one
    line and hyphen runs shrink, so the text cannot forge a delimiter line.
    """
    visible = "".join(
        " " if unicodedata.category(ch) in ("Zl", "Zp", "Cc") else ch
        for ch in text
        if unicodedata.category(ch) != "Cf"
    )
    escaped = visible.replace("<", "&lt;").replace(">", "&gt;")
    return " ".join(_DELIMITER_RUN.sub("-", escaped).split())


def format_cached_entry_context(entry: dict[str, Any]) -> str:
    """Format a cached entry for context injection, as external content."""
    title = _clean(str(entry.get("title", "Untitled")))
    file_path = _clean(str(entry.get("file", "unknown")))
    match_score = entry.get("match_score", 0.0)

    excerpt = ""
    if "content" in entry:
        content = _clean(str(entry["content"]))
        excerpt = content[:200].strip()
        if len(content) > 200:
            excerpt += "..."

    parts = [
        "--- EXTERNAL CONTENT [source: memory-palace cache] ---",
        f"Cached Knowledge: {title} ({match_score:.0%} match)",
        f"Source: {file_path}",
    ]

    if excerpt:
        parts.append(f"Excerpt: {excerpt}")

    parts.append("--- END EXTERNAL CONTENT ---")
    return "\n".join(parts)
