"""
Base classes for pensive review skills."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar


@dataclass
class ReviewFinding:
    """A finding from a code review."""

    file: str
    line: int
    severity: str
    category: str
    message: str
    suggestion: str = ""
    code_snippet: str = ""


@dataclass
class AnalysisResult:
    """Result of an analysis operation."""

    issues: list[ReviewFinding] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    info: dict[str, Any] = field(default_factory=dict)


class BaseReviewSkill:
    """Base class for all review skills with shared utilities."""

    skill_name: ClassVar[str] = "base"
    supported_languages: ClassVar[list[str]] = []

    def __init__(self) -> None:
        """Initialize the skill."""
        self.findings: list[ReviewFinding] = []

    def analyze(self, context: Any, file_path: str) -> AnalysisResult:  # noqa: ARG002 - the override contract names both
        """Analyze a file and return findings.

        Subclasses should override this method to implement specific analysis.
        """
        return AnalysisResult()
