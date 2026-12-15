"""Pattern improvement suggestions."""

from __future__ import annotations

import re
from typing import Any

__all__ = ["ImprovementsMixin"]


class ImprovementsMixin:
    """Suggest improvements for detected patterns."""

    def suggest_improvements(self, code: str) -> dict[str, Any]:
        """Suggest pattern improvements for code.

        Args:
            code: Code to analyze

        Returns:
            Dictionary with improvement suggestions
        """
        suggestions: list[dict[str, str]] = []

        if not code:
            return {"suggestions": suggestions}

        # Nested loop optimization
        if re.search(r"for\s+\w+.*:\s*\n\s+for\s+\w+", code, re.MULTILINE):
            suggestions.append(
                {
                    "issue": "Nested loops detected (O(n\u00b2))",
                    "improvement": "Use a set for O(1) lookups",
                    "before": "for i in items:\n    for j in items:\n"
                    "        if i == j: ...",
                    "after": "seen = set(items)\nfor i in items:\n"
                    "    if i in seen: ...",
                }
            )

        # Growing list without bounds
        if ".append(" in code and "break" not in code:
            suggestions.append(
                {
                    "issue": "Unbounded list growth",
                    "improvement": ("Consider using a bounded collection or generator"),
                    "before": "results = []\nfor item in items:\n"
                    "    results.append(process(item))",
                    "after": ("results = [process(item) for item in items]"),
                }
            )

        return {"suggestions": suggestions}
