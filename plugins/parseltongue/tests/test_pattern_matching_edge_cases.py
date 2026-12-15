"""Edge-case tests for the pattern-matching improvement suggestions.

Covers the empty-input and secondary-detection branches of
``_improvements.py`` that the main suites skip.
"""

from __future__ import annotations

import pytest


class TestImprovementsEmptyInput:
    """Empty source returns an empty, well-formed result."""

    @pytest.mark.unit
    def test_suggest_improvements_returns_no_suggestions_for_empty_code(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN empty code WHEN suggesting improvements THEN list is empty."""
        assert pattern_matching_skill.suggest_improvements("") == {"suggestions": []}


class TestImprovementsDetection:
    """Positive and negative detection branches."""

    @pytest.mark.unit
    def test_suggest_improvements_skips_unbounded_growth_when_loop_breaks(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN append plus break WHEN suggesting THEN no growth warning."""
        code = "for x in xs:\n    out.append(x)\n    break\n"

        issues = [
            s["issue"]
            for s in pattern_matching_skill.suggest_improvements(code)["suggestions"]
        ]

        assert "Unbounded list growth" not in issues

    @pytest.mark.unit
    def test_suggest_improvements_flags_append_without_break(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN append without break WHEN suggesting THEN growth is flagged."""
        code = "out = []\nfor x in xs:\n    out.append(x)\n"

        issues = [
            s["issue"]
            for s in pattern_matching_skill.suggest_improvements(code)["suggestions"]
        ]

        assert issues == ["Unbounded list growth"]

    @pytest.mark.unit
    def test_suggest_improvements_flags_nested_loops(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN nested for loops WHEN suggesting THEN quadratic cost is flagged."""
        code = "for a in xs:\n    for b in xs:\n        pass\n"

        issues = [
            s["issue"]
            for s in pattern_matching_skill.suggest_improvements(code)["suggestions"]
        ]

        assert issues == ["Nested loops detected (O(n\u00b2))"]
