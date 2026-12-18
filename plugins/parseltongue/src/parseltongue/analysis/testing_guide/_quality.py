"""Test quality evaluation functions for the testing guide.

C9 (PR #470 review, issue #485): the prior shape was a stateless
``TestQualityMixin`` class composed into ``TestingGuideSkill`` via
multiple inheritance. The methods carried no state, never called
``self``, and were interchangeable with module-level functions. They
are module-level functions, and the skill class delegates to them.

Returns are still typed via the ``QualityAspects`` /
``QualityAssessment`` / ``QualityEnvelope`` ``TypedDict``s so static
checkers narrow the dict keys callers rely on.
"""

from __future__ import annotations

import re
from typing import Any, Callable, TypedDict


class QualityAspects(TypedDict):
    readability: int
    maintainability: int
    coverage: int
    organization: int


class QualityAssessment(TypedDict):
    score: int
    aspects: QualityAspects
    strengths: list[str]
    weaknesses: list[str]
    improvements: list[str]


class QualityEnvelope(TypedDict):
    quality_assessment: QualityAssessment


#: (detects the practice, score points, aspect raised to 70, strength noted)
_STRENGTH_CHECKS: tuple[tuple[Callable[[str], bool], int, str, str], ...] = (
    (
        lambda code: "@pytest.fixture" in code or "@fixture" in code,
        10,
        "maintainability",
        "Uses pytest fixtures",
    ),
    (
        lambda code: bool(re.search(r"class\s+Test\w+", code)),
        10,
        "organization",
        "Organized in test classes",
    ),
    (
        lambda code: bool(re.search(r'""".*"""', code, re.DOTALL)),
        5,
        "readability",
        "Has docstrings",
    ),
)


def _neutral_quality() -> dict[str, Any]:
    """Return a quality assessment with every score at the neutral 50."""
    return {
        "score": 50,
        "aspects": {
            "readability": 50,
            "maintainability": 50,
            "coverage": 50,
            "organization": 50,
        },
        "strengths": [],
        "weaknesses": [],
        "improvements": [],
    }


def evaluate_test_quality(code: str) -> dict[str, Any]:
    """Evaluate the overall quality of test code.

    Args:
        code: Test code to evaluate

    Returns:
        Dict matching the ``QualityEnvelope`` TypedDict shape:
        ``{"quality_assessment": {"score": int, "aspects": ...,
        "strengths": [...], "weaknesses": [...],
        "improvements": [...]}}``. Callers can narrow with
        ``cast(QualityEnvelope, result)``.
    """
    quality = _neutral_quality()
    if not code:
        return {"quality_assessment": quality}

    score = 50
    for matches, points, aspect, strength in _STRENGTH_CHECKS:
        if matches(code):
            score += points
            quality["aspects"][aspect] = 70
            quality["strengths"].append(strength)

    # Check for assertions
    assert_count = len(re.findall(r"\bassert\b", code))
    if assert_count > 0:
        score += 10
        quality["aspects"]["coverage"] = 70
    else:
        quality["weaknesses"].append("No assertions found")
        quality["improvements"].append("Add assertions")

    # Check for parametrize
    if "parametrize" in code:
        score += 5
        quality["strengths"].append("Uses parametrize")

    quality["score"] = min(100, score)

    return {"quality_assessment": quality}


def evaluate_maintainability(code: str) -> dict[str, Any]:
    """Evaluate the maintainability of test code."""
    maintainability: dict[str, Any] = {
        "score": 50,
        "factors": {
            "fixture_usage": False,
            "data_driven_testing": False,
            "test_organization": False,
            "readability": False,
        },
        "recommendations": [],
    }

    if not code:
        return {"maintainability_analysis": maintainability}

    score = 50

    # Check fixture usage
    if "@pytest.fixture" in code or "@fixture" in code:
        maintainability["factors"]["fixture_usage"] = True
        score += 15

    # Check for data-driven testing
    if "parametrize" in code:
        maintainability["factors"]["data_driven_testing"] = True
        score += 10

    # Check test organization
    if re.search(r"class\s+Test\w+", code):
        maintainability["factors"]["test_organization"] = True
        score += 10

    # Check readability
    if re.search(r'""".*"""', code, re.DOTALL):
        maintainability["factors"]["readability"] = True
        score += 10

    maintainability["score"] = min(100, score)

    if not maintainability["factors"]["fixture_usage"]:
        maintainability["recommendations"].append(
            "Add fixtures for reusable test setup"
        )
    if not maintainability["factors"]["readability"]:
        maintainability["recommendations"].append("Add docstrings to test methods")

    return {"maintainability_analysis": maintainability}


def validate_async_testing(code: str) -> dict[str, Any]:
    """Validate async testing patterns."""
    validation: dict[str, Any] = {
        "uses_pytest_asyncio": False,
        "async_test_count": 0,
        "uses_asyncmock": False,
    }

    if not code:
        return {"async_validation": validation}

    validation["uses_pytest_asyncio"] = "pytest.mark.asyncio" in code

    # Count async test functions
    validation["async_test_count"] = len(re.findall(r"async\s+def\s+test_\w+", code))

    validation["uses_asyncmock"] = "AsyncMock" in code

    return {"async_validation": validation}


__all__ = [
    "QualityAspects",
    "QualityAssessment",
    "QualityEnvelope",
    "evaluate_maintainability",
    "evaluate_test_quality",
    "validate_async_testing",
]
