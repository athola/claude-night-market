"""Recommendation generation for Rust review."""

from __future__ import annotations

from typing import Any, Callable

__all__ = ["ReportingMixin"]

# Rust analysis thresholds
MIN_TEST_COVERAGE = 0.8  # Minimum acceptable test coverage
MAX_DEPENDENCIES = 20  # Maximum recommended dependencies


#: (applies to the analysis, recommendation), in report order
_RECOMMENDATIONS: list[tuple[Callable[[dict[str, Any]], bool], dict[str, str]]] = [
    (
        lambda a: bool(a.get("uses_unsafe")),
        {
            "category": "unsafe",
            "practice": "Document all unsafe code blocks",
            "benefit": "Improves code review and maintenance",
            "implementation": "Add safety documentation to all unsafe blocks",
        },
    ),
    (
        lambda a: bool(a.get("async_code")),
        {
            "category": "async",
            "practice": "Use tokio::time instead of std::thread::sleep",
            "benefit": "Prevents blocking the async runtime",
            "implementation": "Replace blocking ops with async equivalents",
        },
    ),
    (
        lambda a: bool(a.get("test_coverage", 1.0) < MIN_TEST_COVERAGE),
        {
            "category": "testing",
            "practice": "Increase test coverage",
            "benefit": "Catches bugs earlier in development",
            "implementation": "Add unit tests for uncovered code paths",
        },
    ),
    (
        lambda a: bool(a.get("dependency_count", 0) > MAX_DEPENDENCIES),
        {
            "category": "dependencies",
            "practice": "Audit and minimize dependencies",
            "benefit": "Reduces attack surface and build times",
            "implementation": "Review dependencies and remove unused ones",
        },
    ),
    (
        lambda a: bool(a.get("macro_heavy")),
        {
            "category": "macros",
            "practice": "Document complex macros",
            "benefit": "Makes code easier to understand",
            "implementation": "Add doc comments to all custom macros",
        },
    ),
]


class ReportingMixin:
    """Mixin providing Rust best-practice recommendations."""

    def generate_rust_recommendations(
        self,
        analysis: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Generate Rust best practice recommendations.

        Args:
            analysis: Codebase analysis results

        Returns:
            List of recommendation dictionaries, each a fresh copy
        """
        return [dict(rec) for applies, rec in _RECOMMENDATIONS if applies(analysis)]
