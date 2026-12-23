"""Anti-pattern analysis."""

from __future__ import annotations

import re
from typing import Any

__all__ = ["AnalysisPatternMixin"]


class AnalysisPatternMixin:
    """Identify anti-patterns."""

    def identify_anti_patterns(self, code: str) -> dict[str, Any]:
        """Identify anti-patterns in code.

        Args:
            code: Code to analyze

        Returns:
            Dictionary with anti-pattern analysis
        """
        anti_patterns: list[str] = []
        severity = ""
        description = ""

        if not code:
            return {
                "anti_patterns": anti_patterns,
                "severity": severity,
                "description": description,
            }

        # Nested loops
        if re.search(r"for\s+\w+.*:\s*\n\s+for\s+\w+", code, re.MULTILINE):
            anti_patterns.append("nested_loops")
            severity = "performance_issue"
            description = "O(n\u00b2) nested loop detected"

        # Memory leak (growing collection without cleanup)
        if (
            re.search(r"\.append\(", code)
            and not re.search(r"\.(clear|pop|remove)\(", code)
            and ("cache" in code.lower() or "global" in code.lower())
        ):
            anti_patterns.append("memory_leak")
            description = "growing_collection without cleanup"

        # Blocking in async
        if "time.sleep" in code and "async" in code:
            anti_patterns.append("blocking_async")
            description = "event_loop_blocking with time.sleep"

        return {
            "anti_patterns": anti_patterns,
            "severity": severity,
            "description": description,
        }
