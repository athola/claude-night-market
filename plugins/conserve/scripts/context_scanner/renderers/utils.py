"""Display limits, truncation, and token helpers shared by the renderers."""

from __future__ import annotations

import copy

from ..models import Dependency, ScanResult, TruncatedList

# ---------------------------------------------------------------------------
# Display limit constants (PLR2004)
# ---------------------------------------------------------------------------
_MAX_DISPLAY_FILES = 20
_MAX_DISPLAY_ROUTES = 15
_MAX_DISPLAY_HOT_FILES = 8
_MAX_DISPLAY_ENV_VARS = 12
_MAX_DISPLAY_SCHEMAS = 8
_MAX_DISPLAY_CONFIGS = 6
_MAX_DISPLAY_SECTION_ITEMS = 12
_MAX_DISPLAY_SECTION_HOT_FILES = 15
_MAX_DISPLAY_SECTION_ROUTES = 20
_ROUND_THRESHOLD = 100

# ---------------------------------------------------------------------------
# T005: Strategic Summarizer
# ---------------------------------------------------------------------------


def summarize(
    result: ScanResult,
    max_dirs: int = 8,
    max_frameworks: int = 6,
    max_entry_points: int = 5,
) -> ScanResult:
    """Apply truncation limits to scan result in-place."""
    if len(result.directories) > max_dirs:
        result.truncated_dirs = len(result.directories) - max_dirs
        result.directories = result.directories[:max_dirs]

    # Dependencies are cut at render time by summarize_dependencies, which
    # needs the full list to say how many it left out.
    for eco in result.ecosystems:
        if len(eco.frameworks) > max_frameworks:
            eco.frameworks = eco.frameworks[:max_frameworks]
        if len(eco.entry_points) > max_entry_points:
            eco.entry_points = eco.entry_points[:max_entry_points]

    return result


def summarize_dependencies(deps: list[Dependency], max_items: int = 8) -> TruncatedList:
    """Truncate a dependency list with remaining count."""
    if len(deps) <= max_items:
        return TruncatedList(shown=deps, remaining=0)
    return TruncatedList(shown=deps[:max_items], remaining=len(deps) - max_items)


def _round_tokens(n: int) -> str:
    """Round token count to nearest 100 for stable output."""
    if n < _ROUND_THRESHOLD:
        return str(n)
    rounded = round(n / _ROUND_THRESHOLD) * _ROUND_THRESHOLD
    return f"{rounded:,}"


def _copy_result(result: ScanResult) -> ScanResult:
    """Deep copy to prevent mutation of nested lists during rendering."""
    return copy.deepcopy(result)
