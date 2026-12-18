"""Float-equality analysis for Rust review.

Flags `==`/`!=` comparisons against a floating-point literal. IEEE-754
arithmetic rounds, so values that are mathematically equal often differ
in their last bits. An exact equality test then silently misbehaves.

Grounded in the Rust Reference numeric types (src/types/numeric.md) and
clippy::float_cmp. See modules/float-equality.md.
"""

from __future__ import annotations

from typing import Any

from ..rust_review_data import (
    FLOAT_CMP_EXCLUSION_PATTERNS_RE,
    FLOAT_CMP_LHS_RE,
    FLOAT_CMP_REC,
    FLOAT_CMP_RHS_RE,
)
from .line_cache import LineCacheMixin, LineRule

__all__ = ["FloatEqualityMixin"]

# The literal may be on either side. One finding per line is enough, so
# both directions share a group and the first match reports.
_RULES: tuple[tuple[LineRule, ...], ...] = (
    (
        (FLOAT_CMP_RHS_RE, "float_exact_compare", FLOAT_CMP_REC, "clippy::float_cmp"),
        (FLOAT_CMP_LHS_RE, "float_exact_compare", FLOAT_CMP_REC, "clippy::float_cmp"),
    ),
)


class FloatEqualityMixin(LineCacheMixin):
    """Mixin flagging exact equality tests on floating-point literals."""

    def analyze_float_equality(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Detect `==`/`!=` against a float literal.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with float_cmp_issues findings
        """
        content = context.get_file_content(file_path)
        return {
            "float_cmp_issues": self._scan_lines(
                content, FLOAT_CMP_EXCLUSION_PATTERNS_RE, _RULES
            )
        }
