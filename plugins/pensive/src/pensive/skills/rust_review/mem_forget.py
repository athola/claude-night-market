"""Mem-forget analysis for Rust review.

Flags `mem::forget(x)` (skips the destructor, leaking the resource) and
`drop(&x)` (drops a borrow: a no-op that leaves the owned value alive). Both
defeat the deterministic cleanup the destructors chapter describes.

Grounded in the Rust Reference destructors chapter (src/destructors.md)
and clippy::mem_forget / clippy::drop_ref. See modules/mem-forget-audit.md.
"""

from __future__ import annotations

from typing import Any

from ..rust_review_data import (
    DROP_REF_RE,
    DROP_REF_REC,
    MEM_FORGET_EXCLUSION_PATTERNS_RE,
    MEM_FORGET_RE,
    MEM_FORGET_REC,
)
from .line_cache import LineCacheMixin, LineRule

__all__ = ["MemForgetMixin"]

# Rule groups for `_scan_lines`: the two checks are independent.
_RULES: tuple[tuple[LineRule, ...], ...] = (
    ((MEM_FORGET_RE, "mem_forget", MEM_FORGET_REC, "clippy::mem_forget"),),
    ((DROP_REF_RE, "drop_ref", DROP_REF_REC, "clippy::drop_ref"),),
)


class MemForgetMixin(LineCacheMixin):
    """Mixin flagging skipped (`forget`) and no-op (`drop(&x)`) cleanup."""

    def analyze_mem_forget(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Detect `mem::forget` calls and reference drops.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with mem_forget_issues findings
        """
        content = context.get_file_content(file_path)
        return {
            "mem_forget_issues": self._scan_lines(
                content, MEM_FORGET_EXCLUSION_PATTERNS_RE, _RULES
            )
        }
