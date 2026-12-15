"""Design pattern detection skill for parseltongue.

Package layout
--------------
_constants.py      -- shared numeric thresholds and frozen sets
_core.py           -- AST parsing, class/factory/decorator detection,
                      find_patterns, match_patterns
_test_patterns.py  -- recognize_test_patterns
_ddd.py            -- DDD: Entity, Value Object, Repository, Service
_analysis.py       -- anti-patterns
_improvements.py   -- improvement suggestions
"""

from __future__ import annotations

from ._analysis import AnalysisPatternMixin
from ._core import PatternMatchingCoreMixin
from ._ddd import DDDPatternMixin
from ._improvements import ImprovementsMixin
from ._test_patterns import TestPatternMixin

__all__ = ["PatternMatchingSkill"]


class PatternMatchingSkill(
    PatternMatchingCoreMixin,
    TestPatternMixin,
    DDDPatternMixin,
    AnalysisPatternMixin,
    ImprovementsMixin,
):
    """Detect design patterns in Python code using AST analysis."""
