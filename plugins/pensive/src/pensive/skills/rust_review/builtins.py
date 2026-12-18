"""Builtin trait preference analysis for Rust review.

Detects helper functions that should be standard trait
implementations: From/Into/TryFrom/FromStr conversions,
Default/Display/AsRef replacements, error conversion
wrappers, and manual combinator reimplementations.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from ..rust_review_data import (
    BUILTIN_CONVERSION_PATTERNS,
    BUILTIN_CONVERSION_PATTERNS_RE,
    BUILTIN_ERROR_CONVERSION_PATTERNS,
    BUILTIN_ERROR_CONVERSION_PATTERNS_RE,
    BUILTIN_EXCLUSION_PATTERNS,
    BUILTIN_EXCLUSION_PATTERNS_RE,
    BUILTIN_MANUAL_COMBINATOR_PATTERNS,
    BUILTIN_MANUAL_COMBINATOR_PATTERNS_RE,
    BUILTIN_STANDARD_TRAIT_PATTERNS,
    BUILTIN_STANDARD_TRAIT_PATTERNS_RE,
    BUILTIN_TO_METHOD_RE,
    BUILTIN_TO_METHOD_REC,
    BUILTIN_TO_METHOD_TRAIT,
    BUILTIN_TO_STRING_RE,
    BUILTIN_TO_STRING_REC,
    BUILTIN_TO_STRING_TRAIT,
)
from .line_cache import LineCacheMixin

if TYPE_CHECKING:
    import re
    from collections.abc import Sequence

__all__ = ["BuiltinsMixin"]


class BuiltinsMixin(LineCacheMixin):
    """Mixin providing builtin trait preference analysis."""

    _BUILTIN_CONVERSION_PATTERNS: ClassVar[list[tuple[str, str, str]]] = (
        BUILTIN_CONVERSION_PATTERNS
    )
    _BUILTIN_STANDARD_TRAIT_PATTERNS: ClassVar[list[tuple[str, str, str]]] = (
        BUILTIN_STANDARD_TRAIT_PATTERNS
    )
    _BUILTIN_ERROR_CONVERSION_PATTERNS: ClassVar[list[tuple[str, str, str]]] = (
        BUILTIN_ERROR_CONVERSION_PATTERNS
    )
    _BUILTIN_MANUAL_COMBINATOR_PATTERNS: ClassVar[list[tuple[str, str, str, str]]] = (
        BUILTIN_MANUAL_COMBINATOR_PATTERNS
    )
    _BUILTIN_EXCLUSION_PATTERNS: ClassVar[list[str]] = BUILTIN_EXCLUSION_PATTERNS

    def analyze_builtin_preference(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Detect helper functions that should be standard trait impls.

        Flags conversion helpers (From/Into/TryFrom/FromStr),
        standard trait replacements (Default/Display/AsRef),
        error conversion wrappers, and manual combinator
        reimplementations.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with builtin_preference_issues findings
        """
        content = context.get_file_content(file_path)
        lines = self._get_lines(content)
        issues: list[dict[str, Any]] = []
        for i, line in enumerate(lines):
            issues.extend(_line_builtin_issues(i + 1, line))
        issues.extend(_manual_combinator_issues("\n".join(lines)))
        return {"builtin_preference_issues": issues}


def _issue(line_num: int, kind: str, trait: str, recommendation: str) -> dict[str, Any]:
    """Build one builtin-preference finding with an empty clippy lint."""
    return {
        "line": line_num,
        "type": kind,
        "trait": trait,
        "recommendation": recommendation,
        "clippy_lint": "",
    }


def _line_builtin_issues(line_num: int, line: str) -> list[dict[str, Any]]:
    """Return the conversion, standard-trait and error findings for one line.

    Findings keep the order conversion helper, to_string/to_method,
    standard trait, error conversion. Each pattern table reports at
    most its first match. An excluded line yields nothing.
    """
    if any(rx.search(line) for rx in BUILTIN_EXCLUSION_PATTERNS_RE):
        return []
    issues: list[dict[str, Any]] = []
    hit = _first_match(BUILTIN_CONVERSION_PATTERNS_RE, line)
    if hit:
        issues.append(_issue(line_num, "conversion_helper", *hit))
    if BUILTIN_TO_STRING_RE.search(line):
        issues.append(
            _issue(
                line_num,
                "conversion_helper",
                BUILTIN_TO_STRING_TRAIT,
                BUILTIN_TO_STRING_REC,
            )
        )
    elif BUILTIN_TO_METHOD_RE.search(line):
        issues.append(
            _issue(
                line_num,
                "conversion_helper",
                BUILTIN_TO_METHOD_TRAIT,
                BUILTIN_TO_METHOD_REC,
            )
        )
    hit = _first_match(BUILTIN_STANDARD_TRAIT_PATTERNS_RE, line)
    if hit:
        issue = _issue(line_num, "standard_trait", *hit)
        if hit[0] == "Default":
            issue["clippy_lint"] = "clippy::derivable_impls"
        issues.append(issue)
    hit = _first_match(BUILTIN_ERROR_CONVERSION_PATTERNS_RE, line)
    if hit:
        issues.append(_issue(line_num, "error_conversion", *hit))
    return issues


def _first_match(
    table: Sequence[tuple[re.Pattern[str], str, str]], line: str
) -> tuple[str, str] | None:
    """Return ``(trait, recommendation)`` of the first pattern matching ``line``."""
    for rx, trait_name, recommendation in table:
        if rx.search(line):
            return trait_name, recommendation
    return None


def _manual_combinator_issues(joined: str) -> list[dict[str, Any]]:
    """Return manual combinator findings across the whole file text.

    These patterns span lines, so they match against the joined text
    and convert each match offset back to a 1-based line number.
    """
    issues: list[dict[str, Any]] = []
    for (
        rx,
        lint_name,
        replacement,
        clippy_lint,
    ) in BUILTIN_MANUAL_COMBINATOR_PATTERNS_RE:
        for match in rx.finditer(joined):
            issues.append(
                {
                    "line": joined[: match.start()].count("\n") + 1,
                    "type": "manual_combinator",
                    "trait": lint_name,
                    "replacement": replacement,
                    "clippy_lint": clippy_lint,
                }
            )
    return issues
