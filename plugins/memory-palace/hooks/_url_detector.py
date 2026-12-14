#!/usr/bin/env python3
"""URL detector hook for UserPromptSubmit.

Detects URLs in user prompts and signals knowledge-intake processing.
Optimized for speed - most prompts have no URLs.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any

# Simple URL pattern for fast detection (full validation happens later)
# A backtick ends the URL: markdown wraps links in inline code.
_URL_QUICK_PATTERN = re.compile(r'https?://[^\s<>"\'`)\]]+', re.IGNORECASE)

# Sentence punctuation that follows a pasted URL without belonging to it.
_TRAILING_PUNCTUATION = ".,;:!?"

# Domains to skip (not knowledge sources)
_SKIP_DOMAINS = frozenset(
    [
        "localhost",
        "127.0.0.1",
        "github.com/anthropics/claude-code",  # Claude Code repo (we have local docs)
    ],
)

# File extensions that aren't articles/knowledge
_SKIP_EXTENSIONS = frozenset(
    [
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".svg",
        ".ico",
        ".mp4",
        ".mp3",
        ".wav",
        ".webm",
        ".zip",
        ".tar",
        ".gz",
        ".rar",
        ".exe",
        ".dmg",
        ".pkg",
        ".pdf",  # Could be knowledge but needs special handling
    ],
)


def _is_skipped_domain(url_lower: str) -> bool:
    """Return True when the URL's host (or host/path prefix) is a skip entry."""
    rest = url_lower.split("://", 1)[-1]
    authority, _, path = rest.partition("/")
    host = authority.rsplit("@", 1)[-1].split(":", 1)[0]
    if host.startswith("www."):
        host = host[len("www.") :]
    path = re.split(r"[?#]", path, maxsplit=1)[0]
    if path.endswith(".git"):
        path = path[: -len(".git")]
    for domain in _SKIP_DOMAINS:
        if "/" in domain:
            skip_host, _, skip_path = domain.partition("/")
            # Match whole path segments, so claude-code-action is not claude-code.
            if host == skip_host and (
                path == skip_path or path.startswith(skip_path + "/")
            ):
                return True
        elif host == domain:
            return True
    return False


def extract_urls(text: str) -> list[str]:
    """Extract URLs from text quickly."""
    # Fast path: no URL indicators
    if "://" not in text:
        return []

    # dict.fromkeys drops repeats and keeps first-seen order.
    urls = list(
        dict.fromkeys(
            url.rstrip(_TRAILING_PUNCTUATION)
            for url in _URL_QUICK_PATTERN.findall(text)
        )
    )

    # Filter out non-knowledge URLs
    filtered = []
    for url in urls:
        url_lower = url.lower()

        # Skip certain domains. Matched against the host, so a path
        # segment that merely mentions one does not hide an article.
        if _is_skipped_domain(url_lower):
            continue

        # Skip media/binary files
        if any(url_lower.endswith(ext) for ext in _SKIP_EXTENSIONS):
            continue

        filtered.append(url)

    return filtered


def prompt_context(payload: dict[str, Any]) -> str | None:
    """Return the intake hint for the prompt's URLs, or None when it has none."""
    prompt = payload.get("prompt", "")

    # UserPromptSubmit also fires when a background subagent reports back,
    # with no origin field. Its report arrives in a <task-notification>
    # block, and the URLs in it are the agent's, not links the user shared.
    if "<task-notification>" in prompt:
        return None

    # Fast path: no URL indicators
    if "://" not in prompt and "www." not in prompt:
        return None

    urls = extract_urls(prompt)

    if not urls:
        return None

    # Imported here, not at module scope: this hook runs on every
    # prompt and `shared` pulls in memory_palace.paths and xxhash,
    # about 100ms that a prompt with no URL has no use for.
    from shared.config import get_config
    from shared.deduplication import is_known

    config = get_config()
    if not config.get("enabled", True):
        return None

    # One short line, and only for URLs not yet captured. The block this
    # replaced listed every URL, repeated an intake instruction, and added
    # a line for already-indexed URLs: 152 injections, 46K characters, and
    # the skill it recommended ran once.
    new_urls = [url for url in urls if not is_known(url=url)]
    if not new_urls:
        return None
    return (
        f"Memory Palace: {len(new_urls)} new URL(s) in this prompt;"
        " Skill(memory-palace:knowledge-intake) can store them."
    )
