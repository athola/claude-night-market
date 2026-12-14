"""Code review workflow for pensive."""

from __future__ import annotations

import importlib
import logging
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from pensive.config.configuration import Configuration
from pensive.exceptions import AnalysisError
from pensive.skills.unified_review import UnifiedReviewSkill
from pensive.utils.severity_mapper import count_by_severity

logger = logging.getLogger(__name__)

# Dependency and cache directories only. The harden scanner also skips
# build, dist and vendor, which in a code review can be the source itself.
_REVIEW_SKIP_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "site-packages",
        ".eggs",
        "__pycache__",
        ".tox",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        ".uv-cache",
        ".cargo",
    }
)


class CodeReviewWorkflow:
    """Manages code review execution."""

    def __init__(self, config: Any = None) -> None:
        """Initialize workflow."""
        self.config = config or {}
        self._skill_registry: dict[str, Any] = {}
        self._errors: list[str] = []
        self._skipped_skills: list[str] = []
        self._warnings: list[str] = []

    def configure(self, settings: dict[str, Any]) -> None:
        """Configure workflow."""
        if isinstance(self.config, Configuration):
            for key, setting in settings.items():
                self.config.set(key, setting)
        else:
            self.config.update(settings)

    @property
    def _configuration(self) -> Configuration:
        """Read the config through ``Configuration`` whatever shape it came in.

        ``run_code_review`` passes a plain dict, and reading only a
        ``Configuration`` dropped its exclude and skill settings.
        """
        if isinstance(self.config, Configuration):
            return self.config
        return Configuration(self.config)

    def _excluded(self, rel: Path) -> bool:
        """Report whether ``rel`` matches a configured exclude pattern.

        fnmatch needs the separator in ``**/tests/**``, so the pattern is
        also tried without its leading ``**/`` to match a top-level
        ``tests/``.
        """
        path = str(rel)
        return any(
            fnmatch(path, pattern)
            or (pattern.startswith("**/") and fnmatch(path, pattern[3:]))
            for pattern in self._configuration.exclude_patterns
        )

    def execute_full_review(self, repo_path: Path | str) -> dict[str, Any]:
        """Execute full repository review.

        Args:
            repo_path: Path to the repository.

        Returns:
            Dictionary containing findings, summary, recommendations, and metrics.

        A skill that raises ``AnalysisError`` (its way of reporting a
        recoverable failure) or an ``OSError`` is skipped and named in
        ``errors`` and ``skipped_skills``. Any other exception propagates.

        Only a result whose ``info`` carries a ``findings`` list counts as a
        review. When no skill returned one, the summary says the code was
        not reviewed. It never reports unreviewed code as clean.
        """
        repo_path = Path(repo_path)
        self._errors = []
        self._skipped_skills = []
        self._warnings = []

        # Collect all files to analyze
        files = self._collect_files(repo_path)

        # Determine which skills to run
        skills_to_run = self._determine_skills(repo_path, files)

        # Execute skills and collect findings
        all_findings: list[dict[str, Any]] = []
        reviewing_skills: list[str] = []
        for skill_name in skills_to_run:
            try:
                skill = self._get_skill(skill_name)
                if skill:
                    # Create a simple context for the skill
                    context = _ReviewContext(repo_path, files)
                    result = skill.analyze(context, "")
                    if result and "findings" in getattr(result, "info", {}):
                        all_findings.extend(result.info["findings"])
                        reviewing_skills.append(skill_name)
                else:
                    self._skipped_skills.append(skill_name)
            except (AnalysisError, OSError) as e:
                err = AnalysisError(f"{skill_name}: {e}")
                logger.warning("Skill execution failed: %s", err)
                self._errors.append(str(err))
                self._skipped_skills.append(skill_name)

        # Generate summary and recommendations
        if reviewing_skills:
            summary = self._generate_summary(all_findings)
            recommendations = self._generate_recommendations(all_findings)
        else:
            ran = ", ".join(s for s in skills_to_run if s not in self._skipped_skills)
            summary = (
                f"No skill reported findings (ran: {ran or 'none'}); "
                "the code was not reviewed."
            )
            recommendations = [
                "Register a file-level skill such as bug-review, "
                "or run it through execute_skills"
            ]

        return {
            "findings": all_findings,
            "summary": summary,
            "recommendations": recommendations,
            "metrics": {
                "files_analyzed": len(files),
                "skills_executed": len(skills_to_run) - len(self._skipped_skills),
                "skills_with_findings": len(reviewing_skills),
                "total_findings": len(all_findings),
            },
            "errors": self._errors if self._errors else None,
            "skipped_skills": self._skipped_skills if self._skipped_skills else None,
            "warnings": self._warnings if self._warnings else None,
        }

    def execute_skills(
        self,
        skill_names: list[str],
        context: Any,
    ) -> list[Any]:
        """Execute multiple review skills and collect results.

        Args:
            skill_names: List of skill names to execute
            context: Execution context

        Returns:
            One entry per skill name: its result, or None when the skill is
            unknown or raised ``AnalysisError`` or ``OSError``. Any other
            exception propagates.
        """
        results: list[Any] = []

        for skill_name in skill_names:
            try:
                skill = self._get_skill(skill_name)
                if skill:
                    result = skill.analyze(context, "")
                    results.append(result)
                else:
                    results.append(None)
            except (AnalysisError, OSError) as e:
                # Partial failure - record error and continue
                logger.warning(
                    "Skill %r failed during execute_skills: %s",
                    skill_name,
                    AnalysisError(str(e)),
                )
                results.append(None)

        return results

    # A-03: hold the suffix set as a frozenset literal so the set
    # is built once at class load. This avoids allocating a list on
    # every call to _collect_files.
    _CODE_SUFFIXES = frozenset({".py", ".rs", ".js", ".ts", ".java", ".go"})
    # Skill selection keys on these names, which have no code suffix.
    _BUILD_FILE_NAMES = frozenset({"Makefile", "makefile", "Cargo.toml"})

    def _collect_files(self, repo_path: Path) -> list[str]:
        """Collect repository code files in a single tree walk."""
        collected = []
        for f in repo_path.rglob("*"):
            rel = f.relative_to(repo_path)
            if (
                any(part in _REVIEW_SKIP_DIRS for part in rel.parts)
                or self._excluded(rel)
                or not f.is_file()
            ):
                continue
            if f.suffix in self._CODE_SUFFIXES or f.name in self._BUILD_FILE_NAMES:
                collected.append(str(rel))
        return collected

    def _determine_skills(self, repo_path: Path, files: list[str]) -> list[str]:
        """Determine skills to run based on content.

        UnifiedReviewSkill.select_review_skills owns the heuristic. Its
        general "code-reviewer" entry maps to this workflow's unified-review.
        """
        context = _ReviewContext(repo_path, files)
        selected = UnifiedReviewSkill().select_review_skills(context)
        named = ["unified-review" if s == "code-reviewer" else s for s in selected]
        enabled = self._configuration.enabled_skills
        if not enabled:
            return named
        kept = [s for s in named if s in enabled]
        if kept:
            return kept
        # An empty run would review nothing, which a configured skill list
        # never means to ask for.
        warning = (
            f"pensive.skills {enabled} matched none of the skills selected "
            f"for this repository ({', '.join(named)}); ran the default "
            "selection instead"
        )
        logger.warning(warning)
        self._warnings.append(warning)
        return named

    def _generate_summary(self, findings: list[dict[str, Any]]) -> str:
        """Generate findings summary."""
        if not findings:
            return "No issues found during code review."

        counts = count_by_severity(findings)
        critical = counts["critical"]
        high = counts["high"]
        medium = counts["medium"]
        low = counts["low"]

        return (
            f"Found {len(findings)} issues: "
            f"{critical} critical, {high} high, {medium} medium, {low} low"
        )

    def _generate_recommendations(self, findings: list[dict[str, Any]]) -> list[str]:
        """Generate recommendations."""
        recommendations = []

        if any(f.get("severity") == "critical" for f in findings):
            recommendations.append("Address critical security issues immediately")

        if any(f.get("severity") == "high" for f in findings):
            recommendations.append("Review and fix high-priority issues")

        if not recommendations:
            recommendations.append("Code looks good - continue with best practices")

        return recommendations

    def _get_skill(self, skill_name: str) -> Any:
        """Retrieve a skill instance by name.

        Args:
            skill_name: Name of the skill.

        Returns:
            Skill instance or None.
        """
        # Check registry first
        if skill_name in self._skill_registry:
            return self._skill_registry[skill_name]

        # Try to import skill dynamically
        skill_map = {
            "rust-review": "pensive.skills.rust_review.RustReviewSkill",
            "api-review": "pensive.skills.api_review.ApiReviewSkill",
            "bug-review": "pensive.skills.bug_review.BugReviewSkill",
            "architecture-review": (
                "pensive.skills.architecture_review.ArchitectureReviewSkill"
            ),
            "test-review": "pensive.skills.test_review.TestReviewSkill",
            "unified-review": "pensive.skills.unified_review.UnifiedReviewSkill",
            "makefile-review": "pensive.skills.makefile_review.MakefileReviewSkill",
            "math-review": "pensive.skills.math_review.MathReviewSkill",
        }

        if skill_name in skill_map:
            module_path, class_name = skill_map[skill_name].rsplit(".", 1)
            try:
                module = importlib.import_module(module_path)
                skill_class = getattr(module, class_name)
                return skill_class()
            except (ImportError, AttributeError):
                return None

        return None

    def register_skill(self, name: str, skill: Any) -> None:
        """Register a skill for use in workflows.

        Args:
            name: Skill name
            skill: Skill instance
        """
        self._skill_registry[name] = skill


class _ReviewContext:
    """Simple context for skill execution."""

    def __init__(self, repo_path: Path, files: list[str]) -> None:
        self.repo_path = repo_path
        self.working_dir = repo_path
        self._files = files
        # Memoize file contents by filename for the life of this context.
        # A review pass runs roughly twenty analyze_* mixins over the same
        # files. Without this, each mixin re-reads the file from disk. The
        # repo is a static snapshot during one review, so caching is safe.
        self._content_cache: dict[str, str] = {}

    def get_files(self) -> list[str]:
        """Get list of files."""
        return self._files

    def get_file_content(self, filename: str = "") -> str:
        """Return file content. An empty name selects the first listed file."""
        if not filename:
            if not self._files:
                return ""
            filename = self._files[0]
        cached = self._content_cache.get(filename)
        if cached is not None:
            return cached
        file_path = self.repo_path / filename
        content = (
            file_path.read_text(encoding="utf-8", errors="replace")
            if file_path.exists()
            else ""
        )
        self._content_cache[filename] = content
        return content
