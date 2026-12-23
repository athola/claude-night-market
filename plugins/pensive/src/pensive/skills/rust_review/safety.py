"""Unsafe code and memory safety analysis for Rust review."""

from __future__ import annotations

import re
from typing import Any

from ..rust_review_data import (
    LARGE_OFFSET_RE,
    LIFETIME_ANNOTATION_RE,
    POINTER_OFFSET_RE,
    UNSAFE_BLOCK_RE,
    UNSAFE_FN_RE,
)
from .line_cache import LineCacheMixin, described_finding

__all__ = ["SafetyMixin"]

_SAFETY_DOC_RE = re.compile(r"(?i)safety|# SAFETY|/// # Safety")

#: (finding type, description) for each memory-safety detector
_POINTER_OFFSET = ("pointer_offset", "Raw pointer offset operation")
_LARGE_OFFSET = ("potential_overflow", "Large offset - buffer overflow risk")
_BOX_FROM_RAW = ("box_from_raw", "Box::from_raw - manual memory management")
_LIFETIME = ("lifetime_annotation", "Lifetime annotation - verify correctness")


class SafetyMixin(LineCacheMixin):
    """Mixin providing unsafe code block and memory safety analysis."""

    def _has_safety_doc(
        self, lines: list[str], line_idx: int, lookback: int = 5
    ) -> bool:
        for j in range(max(0, line_idx - lookback), line_idx):
            if _SAFETY_DOC_RE.search(lines[j]):
                return True
        return False

    def analyze_unsafe_code(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Analyze unsafe code blocks in Rust files.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with unsafe_blocks analysis
        """
        content = context.get_file_content(file_path)
        unsafe_blocks = []

        lines = self._get_lines(content)
        for i, line in enumerate(lines):
            if UNSAFE_BLOCK_RE.search(line):
                unsafe_blocks.append(
                    {
                        "line": i + 1,
                        "type": "unsafe_block",
                        "lacks_documentation": not self._has_safety_doc(lines, i),
                    }
                )

            if UNSAFE_FN_RE.search(line):
                unsafe_blocks.append(
                    {
                        "line": i + 1,
                        "type": "unsafe_function",
                        "lacks_documentation": not self._has_safety_doc(lines, i),
                    }
                )

        return {
            "unsafe_blocks": unsafe_blocks,
        }

    def analyze_memory_safety(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Analyze memory safety issues.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with memory safety analysis
        """
        content = context.get_file_content(file_path)
        unsafe_operations = []
        buffer_overflows = []
        use_after_free = []
        lifetime_issues = []

        lines = self._get_lines(content)
        for i, line in enumerate(lines):
            n = i + 1
            if POINTER_OFFSET_RE.search(line):
                unsafe_operations.append(described_finding(n, *_POINTER_OFFSET))
                if LARGE_OFFSET_RE.search(line):
                    buffer_overflows.append(described_finding(n, *_LARGE_OFFSET))
            if "Box::into_raw" in line:
                freed = _box_free_issue(lines, i)
                if freed is not None:
                    use_after_free.append(freed)
            if "Box::from_raw" in line:
                unsafe_operations.append(described_finding(n, *_BOX_FROM_RAW))
            if LIFETIME_ANNOTATION_RE.search(line) or "lifetime" in line.lower():
                lifetime_issues.append(described_finding(n, *_LIFETIME))

        return {
            "unsafe_operations": unsafe_operations,
            "buffer_overflows": buffer_overflows,
            "use_after_free": use_after_free,
            "lifetime_issues": lifetime_issues,
        }


def _box_free_issue(lines: list[str], index: int) -> dict[str, Any] | None:
    """Return the first ``Box::from_raw`` within 19 lines after ``index``, or None.

    A ``Box::into_raw`` at ``index`` paired with a later ``from_raw`` is
    where a use after free can creep in.
    """
    for j in range(index + 1, min(len(lines), index + 20)):
        if "Box::from_raw" in lines[j]:
            return described_finding(
                j + 1, "box_free", "Box::from_raw - validate no use after"
            )
    return None
