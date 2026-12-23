"""Shared utilities for memory-palace hooks.

Names are re-exported lazily: importing any ``shared.<module>`` runs this
file first, and loading every submodule here made a hook that needs one
of them pay for all of them, YAML included.
"""

from __future__ import annotations

import importlib
from typing import Any

_EXPORTS = {
    "CONFIG_DEFAULTS": "config",
    "get_config": "config",
    "should_process_path": "config",
    "get_content_hash": "deduplication",
    "is_known": "deduplication",
    "needs_update": "deduplication",
    "update_index": "deduplication",
    "format_cached_entry_context": "formatting",
    "extract_query_intent": "query_classifier",
    "is_evergreen": "query_classifier",
    "needs_freshness": "query_classifier",
    "SafetyCheckResult": "safety_checks",
    "SafetyCheckTimeoutError": "safety_checks",
    "is_safe_content": "safety_checks",
}

__all__ = [
    "CONFIG_DEFAULTS",
    "SafetyCheckResult",
    "SafetyCheckTimeoutError",
    "extract_query_intent",
    "format_cached_entry_context",
    "get_config",
    "get_content_hash",
    "is_evergreen",
    "is_known",
    "is_safe_content",
    "needs_freshness",
    "needs_update",
    "should_process_path",
    "update_index",
]


def __getattr__(name: str) -> Any:
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(importlib.import_module(f".{module}", __name__), name)
