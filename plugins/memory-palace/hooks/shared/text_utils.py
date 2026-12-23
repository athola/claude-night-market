"""Shared text utilities for memory-palace hooks and scripts."""

from __future__ import annotations

import re

# Redaction, not detection: anything shaped like a credential is dropped
# before it can be written to a file that outlives the session.
SECRET_PATTERN = re.compile(
    r"((?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}"
    r"|api[_-]?key\s*[:=]\s*\S+|(?:pass(?:word|wd)?|secret|token)\s*[:=]\s*\S+)",
    re.IGNORECASE,
)


def slugify(text: str, max_length: int = 50) -> str:
    """Convert text to URL-safe slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower())
    slug = slug.strip("-")
    if len(slug) > max_length:
        slug = slug[:max_length].rsplit("-", 1)[0]
    return slug or "untitled"
