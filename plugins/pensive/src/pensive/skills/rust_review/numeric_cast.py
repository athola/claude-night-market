"""Numeric cast-safety analysis for Rust review.

Flags `as` casts that lose information, where the *shape* of the cast
makes the loss provable without type inference:

- a usize length/size (`.len()`/`.count()`/`.capacity()`) narrowed to a
  fixed-width integer (truncation)
- a cast to the smallest integer types `u8`/`i8`, which cannot widen
- a cast to `f32`, the precision-loss target for f64/i64/u64 sources

Grounded in the Rust Reference type-cast rules
(src/expressions/operator-expr.md) and clippy::cast_possible_truncation /
clippy::cast_precision_loss. See modules/numeric-cast-safety.md.
"""

from __future__ import annotations

from typing import Any

from ..rust_review_data import (
    NUMERIC_BYTE_CAST_RE,
    NUMERIC_BYTE_CAST_REC,
    NUMERIC_CAST_EXCLUSION_PATTERNS_RE,
    NUMERIC_F32_CAST_RE,
    NUMERIC_F32_CAST_REC,
    NUMERIC_LEN_TRUNCATION_CAST_RE,
    NUMERIC_LEN_TRUNCATION_CAST_REC,
)
from .line_cache import LineCacheMixin, LineRule

__all__ = ["NumericCastMixin"]

# A `.len() as u8` is the more specific length-truncation finding, so it
# shares a group with the byte cast and is not double-reported. The f32
# precision check is independent.
_RULES: tuple[tuple[LineRule, ...], ...] = (
    (
        (
            NUMERIC_LEN_TRUNCATION_CAST_RE,
            "length_truncation_cast",
            NUMERIC_LEN_TRUNCATION_CAST_REC,
            "clippy::cast_possible_truncation",
        ),
        (
            NUMERIC_BYTE_CAST_RE,
            "narrowing_to_byte_cast",
            NUMERIC_BYTE_CAST_REC,
            "clippy::cast_possible_truncation",
        ),
    ),
    (
        (
            NUMERIC_F32_CAST_RE,
            "precision_loss_cast",
            NUMERIC_F32_CAST_REC,
            "clippy::cast_precision_loss",
        ),
    ),
)


class NumericCastMixin(LineCacheMixin):
    """Mixin flagging lossy `as` casts the compiler will not warn on."""

    def analyze_numeric_cast_safety(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Detect truncating and precision-losing `as` casts.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with numeric_cast_issues findings
        """
        content = context.get_file_content(file_path)
        return {
            "numeric_cast_issues": self._scan_lines(
                content, NUMERIC_CAST_EXCLUSION_PATTERNS_RE, _RULES
            )
        }
