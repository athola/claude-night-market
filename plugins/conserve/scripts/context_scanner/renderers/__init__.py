"""Markdown, JSON, wiki, and blast radius rendering.

The submodules split one module by output. Every name callers imported
from ``renderers`` is re-exported here, so ``from .renderers import ...``
keeps working.
"""

from __future__ import annotations

from .blast import render_blast_radius
from .markdown import (
    _VALID_SECTIONS,
    render_json,
    render_markdown,
    render_section,
)
from .utils import (
    _copy_result,
    _round_tokens,
    summarize,
    summarize_dependencies,
)
from .wiki import classify_topics, generate_wiki

__all__ = [
    "_VALID_SECTIONS",
    "_copy_result",
    "_round_tokens",
    "classify_topics",
    "generate_wiki",
    "render_blast_radius",
    "render_json",
    "render_markdown",
    "render_section",
    "summarize",
    "summarize_dependencies",
]
