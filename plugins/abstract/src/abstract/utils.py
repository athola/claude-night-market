"""Common utilities for Abstract scripts.

Provide utility functions for:
- Project and config discovery
- Frontmatter extraction and validation
- Skill file discovery and loading
- Analysis helpers (scoring, sections, dependencies)
- JSON loading helpers

For token-related utilities, use the `tokens` module directly.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import yaml

from .config import AbstractConfig, SkillValidationConfig
from .frontmatter import FrontmatterProcessor
from .markdown_fields import extract_bold_field, extract_section
from .paths import (
    get_config_dir,
    get_learnings_path,
    get_log_directory,
    get_observability_dir,
)

# Re-exported so existing ``utils.safe_json_load`` callers are unchanged.
# The helper is in a stdlib-only module a hook can import without
# PyYAML.
from .stdlib_helpers import safe_json_load

logger = logging.getLogger(__name__)

__all__ = [
    "check_meta_skill_indicators",
    "count_sections",
    "extract_dependencies",
    # Frontmatter utilities
    "extract_section",
    "find_dependency_file",
    # Project utilities
    "find_project_root",
    # Path utilities
    "get_config_dir",
    "extract_bold_field",
    "get_learnings_path",
    "get_log_directory",
    "get_observability_dir",
    # Skill file utilities
    "find_skill_files",
    # Analysis utilities
    "format_score",
    "get_skill_name",
    "load_config_with_defaults",
    "load_skill_file",
    # JSON utilities
    "safe_json_load",
]


def find_project_root(start_path: Path) -> Path:
    """Find the project root by walking up until we find config/ directory.

    Args:
        start_path: Path to start searching from.

    Returns:
        Path to project root directory.

    """
    current = start_path.resolve()
    while current.parent != current:
        if (current / "config").exists() or (current / "pyproject.toml").exists():
            return current
        current = current.parent
    return Path.cwd()


def load_config_with_defaults(project_root: Path | None = None) -> AbstractConfig:
    """Load configuration from YAML with defaults.

    Args:
        project_root: The root directory of the project. If None, auto-detects.

    Returns:
        AbstractConfig instance.

    """
    if project_root is None:
        project_root = find_project_root(Path.cwd())

    config_file = project_root / "config" / "abstract_config.yaml"

    if config_file.exists():
        try:
            return AbstractConfig.from_yaml(config_file)
        except (OSError, yaml.YAMLError, TypeError) as e:
            logger.debug(f"Failed to load config from {config_file}: {e}")

    return AbstractConfig()


def check_meta_skill_indicators(
    content: str,
    config: SkillValidationConfig,
    skill_name: str,
) -> str | None:
    """Check if skill has meta-skill indicators.

    Args:
        content: The skill content (without frontmatter).
        config: Validation configuration.
        skill_name: Name of the skill directory.

    Returns:
        Warning message if no indicators found, None otherwise.

    """
    meta_indicators = config.META_INDICATORS or []
    meta_exceptions = config.META_SKILL_EXCEPTIONS or []
    has_meta_indicator = any(
        re.search(rf"\b{indicator}\b", content, re.IGNORECASE)
        for indicator in meta_indicators
    )

    if not has_meta_indicator and skill_name not in meta_exceptions:
        return "WARNING: Should have meta-skill indicators"

    return None


def find_skill_files(directory: Path) -> list[Path]:
    """Find all SKILL.md files in a directory recursively.

    Args:
        directory: Directory to search.

    Returns:
        List of paths to SKILL.md files, sorted by path.

    """
    if not directory.exists():
        return []
    # A SKILL.md under a tests/ directory is a fixture: data some test
    # plants on purpose (a broken reference, a missing section), not a
    # skill the plugin ships. Validating it as one fails the suite on
    # the defect the test exists to detect.
    return sorted(
        path
        for path in directory.rglob("SKILL.md")
        if "tests" not in path.relative_to(directory).parts
    )


def load_skill_file(skill_path: Path) -> tuple[str, dict]:
    """Load a skill file and parse its frontmatter.

    Delegates to FrontmatterProcessor.parse_file() for file reading.

    Args:
        skill_path: Path to SKILL.md file.

    Returns:
        Tuple of (content, frontmatter_dict).

    Raises:
        FileNotFoundError: If skill file doesn't exist.

    """
    if not skill_path.exists():
        msg = f"Skill not found: {skill_path}"
        raise FileNotFoundError(msg)

    content = skill_path.read_text()
    result = FrontmatterProcessor.parse(content, required_fields=[])

    return content, result.parsed


def get_skill_name(frontmatter: dict, skill_path: Path) -> str:
    """Get skill name from frontmatter or filename.

    Args:
        frontmatter: Parsed frontmatter dictionary.
        skill_path: Path to skill file.

    Returns:
        Skill name string.

    """
    name = frontmatter.get("name", skill_path.stem)
    return str(name)


def format_score(score: float, max_score: float = 100) -> str:
    """Format a score for display.

    Args:
        score: The score value.
        max_score: Maximum possible score.

    Returns:
        Formatted score string (e.g., "85.0/100").

    """
    return f"{score:.1f}/{max_score}"


# A backtick fence's info string may not hold a backtick.
_FENCE_RE = re.compile(r"^\s*(`{3,}(?!.*`)|~{3,})")


def next_fence(fence: str, line: str) -> str:
    """Return the fence marker open after *line*, or "" outside a fence.

    CommonMark closes a fence only on the same character, at least as
    long, with nothing after it, so a ``` line inside a ```` block, or a
    ~~~ line inside a ``` block, is code rather than a close.
    """
    match = _FENCE_RE.match(line)
    if not match:
        return fence
    marker = match.group(1)
    if not fence:
        return marker
    closes = (
        marker[0] == fence[0]
        and len(marker) >= len(fence)
        and not line.strip()[len(marker) :].strip()
    )
    return "" if closes else fence


def count_sections(content: str, level: int = 1) -> int:
    """Count markdown sections at a specific heading level.

    Args:
        content: Markdown content.
        level: Heading level (1 for #, 2 for ##, etc).

    Returns:
        Number of sections found.

    """
    heading = re.compile(rf"^{'#' * level}\s+")
    count = 0
    fence = ""
    for line in content.splitlines():
        # A "# comment" inside a fenced shell block is code, not a heading.
        was_open = fence
        fence = next_fence(fence, line)
        if not was_open and not fence and heading.match(line):
            count += 1
    return count


def extract_dependencies(frontmatter: dict) -> list[str]:
    """Extract dependencies from frontmatter.

    Args:
        frontmatter: Parsed frontmatter dictionary.

    Returns:
        List of dependency names.

    """
    deps = frontmatter.get("dependencies", [])
    if isinstance(deps, list):
        return deps
    if isinstance(deps, str):
        return [d.strip() for d in deps.split(",") if d.strip()]
    return []


def find_dependency_file(skill_path: Path, dependency_name: str) -> Path | None:
    """Find the SKILL.md file for a dependency.

    Args:
        skill_path: Path to the skill file that has the dependency.
        dependency_name: Name of the dependency to find.

    Returns:
        Path to dependency SKILL.md if found, None otherwise.

    """
    search_paths = [
        skill_path.parent / f"{dependency_name}.md",
        skill_path.parent / dependency_name / "SKILL.md",
        skill_path.parent.parent / "skills" / dependency_name / "SKILL.md",
        skill_path.parent.parent / dependency_name / "SKILL.md",
    ]

    for path in search_paths:
        if path.exists():
            return path

    return None
