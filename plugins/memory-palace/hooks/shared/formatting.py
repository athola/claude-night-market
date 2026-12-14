"""Formatting utilities for cached knowledge entries."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

# Role and instruction tags a page can carry to address the model.
_ROLE_TAGS = re.compile(
    r"</?\s*(system|assistant|human|user|important|instructions?)\b[^>]*>",
    re.IGNORECASE,
)


def _clean(text: str) -> str:
    """Drop invisible format characters and role tags from external text.

    Follows Skill(leyline:content-sanitization): a cached entry began as a
    web page, so its title and excerpt are external content even after a
    person reviewed the capture.
    """
    visible = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return _ROLE_TAGS.sub("", visible)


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
