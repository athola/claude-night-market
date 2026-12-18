"""Native type-modeling analysis for Rust review.

Detects code that compares or branches on bare primitives where a
native Rust enum would let the compiler check every case. Two crisp,
low-false-positive ports are flagged:

- stringly-typed comparisons (`status == "active"`) that should be an
  enum compared with `matches!`/`==`
- boolean-blind signatures (two or more `: bool` params) that should
  take two-variant enums

Newtype and type-state are intentionally documentation-only (see
modules/native-type-modeling.md) because reliable static detection of them
produces too many false positives at I/O and storage boundaries.
"""

from __future__ import annotations

from typing import Any

from ..rust_review_data import (
    NATIVE_BOOLEAN_BLINDNESS_RE,
    NATIVE_BOOLEAN_BLINDNESS_REC,
    NATIVE_INT_STATE_CONST_RE,
    NATIVE_INT_STATE_CONST_REC,
    NATIVE_MODELING_EXCLUSION_PATTERNS_RE,
    NATIVE_STRINGLY_COMPARISON_RE,
    NATIVE_STRINGLY_COMPARISON_REC,
)
from .line_cache import LineCacheMixin, LineRule

__all__ = ["NativeModelingMixin"]

# Rule groups for `_scan_lines`: the three checks are independent.
_RULES: tuple[tuple[LineRule, ...], ...] = (
    (
        (
            NATIVE_STRINGLY_COMPARISON_RE,
            "stringly_typed_comparison",
            NATIVE_STRINGLY_COMPARISON_REC,
            "clippy::match_like_matches_macro",
        ),
    ),
    (
        (
            NATIVE_BOOLEAN_BLINDNESS_RE,
            "boolean_blindness",
            NATIVE_BOOLEAN_BLINDNESS_REC,
            "clippy::fn_params_excessive_bools",
        ),
    ),
    (
        (
            NATIVE_INT_STATE_CONST_RE,
            "magic_number_state_constant",
            NATIVE_INT_STATE_CONST_REC,
            "",
        ),
    ),
)


class NativeModelingMixin(LineCacheMixin):
    """Mixin suggesting ports to native enum-based type modeling."""

    def analyze_native_type_modeling(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Detect primitives that should be modeled as enums.

        Flags stringly-typed comparisons and boolean-blind function
        signatures, recommending native enum modeling so the compiler
        checks the cases exhaustively.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with native_type_modeling_issues findings
        """
        content = context.get_file_content(file_path)
        return {
            "native_type_modeling_issues": self._scan_lines(
                content, NATIVE_MODELING_EXCLUSION_PATTERNS_RE, _RULES
            )
        }
