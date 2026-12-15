"""Recommendation generation for Rust review."""

from __future__ import annotations

from typing import Any

__all__ = ["ReportingMixin"]

# Rust analysis thresholds
MIN_TEST_COVERAGE = 0.8  # Minimum acceptable test coverage
MAX_DEPENDENCIES = 20  # Maximum recommended dependencies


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
            List of recommendation dictionaries
        """
        recommendations = []

        if analysis.get("uses_unsafe"):
            recommendations.append(
                {
                    "category": "unsafe",
                    "practice": "Document all unsafe code blocks",
                    "benefit": "Improves code review and maintenance",
                    "implementation": ("Add safety documentation to all unsafe blocks"),
                }
            )

        if analysis.get("async_code"):
            recommendations.append(
                {
                    "category": "async",
                    "practice": ("Use tokio::time instead of std::thread::sleep"),
                    "benefit": "Prevents blocking the async runtime",
                    "implementation": ("Replace blocking ops with async equivalents"),
                }
            )

        if analysis.get("test_coverage", 1.0) < MIN_TEST_COVERAGE:
            recommendations.append(
                {
                    "category": "testing",
                    "practice": "Increase test coverage",
                    "benefit": "Catches bugs earlier in development",
                    "implementation": ("Add unit tests for uncovered code paths"),
                }
            )

        if analysis.get("dependency_count", 0) > MAX_DEPENDENCIES:
            recommendations.append(
                {
                    "category": "dependencies",
                    "practice": "Audit and minimize dependencies",
                    "benefit": "Reduces attack surface and build times",
                    "implementation": ("Review dependencies and remove unused ones"),
                }
            )

        if analysis.get("macro_heavy"):
            recommendations.append(
                {
                    "category": "macros",
                    "practice": "Document complex macros",
                    "benefit": "Makes code easier to understand",
                    "implementation": ("Add doc comments to all custom macros"),
                }
            )

        return recommendations
