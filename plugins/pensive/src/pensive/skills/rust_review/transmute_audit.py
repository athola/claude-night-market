"""Transmute-audit analysis for Rust review.

Flags `mem::transmute` and `transmute_copy` calls. A transmute
reinterprets the source bytes as the target type with no layout check,
so it is undefined behavior whenever the two layouts disagree. The
Reference lists producing such an invalid value under behavior
considered undefined (src/behavior-considered-undefined.md).

Grounded in the Rust Reference and clippy::transmute_* family. See
modules/transmute-audit.md.
"""

from __future__ import annotations

from typing import Any

from ..rust_review_data import (
    TRANSMUTE_COPY_RE,
    TRANSMUTE_COPY_REC,
    TRANSMUTE_EXCLUSION_PATTERNS_RE,
    TRANSMUTE_RE,
    TRANSMUTE_REC,
)
from .line_cache import LineCacheMixin, LineRule

__all__ = ["TransmuteAuditMixin"]

# The more dangerous sibling comes first. `transmute_copy` is never
# matched by TRANSMUTE_RE (the name is followed by `_`, not a call), so
# the two are mutually exclusive anyway.
_RULES: tuple[tuple[LineRule, ...], ...] = (
    (
        (
            TRANSMUTE_COPY_RE,
            "transmute_copy",
            TRANSMUTE_COPY_REC,
            "clippy::transmute_copy",
        ),
        (TRANSMUTE_RE, "transmute", TRANSMUTE_REC, "clippy::transmute_int_to_float"),
    ),
)


class TransmuteAuditMixin(LineCacheMixin):
    """Mixin flagging byte-reinterpreting `transmute` calls."""

    def analyze_transmute_safety(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Detect `transmute` / `transmute_copy` calls.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with transmute_issues findings
        """
        content = context.get_file_content(file_path)
        return {
            "transmute_issues": self._scan_lines(
                content, TRANSMUTE_EXCLUSION_PATTERNS_RE, _RULES
            )
        }
