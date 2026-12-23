"""The python-async and python-packaging skills describe tools that exist.

Both skills were rewritten from general tutorials into pointers at this
plugin's analyzers. A pointer is only useful while it resolves, so these
tests read the names the skills cite and check them against the package.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from parseltongue.analysis import async_analysis
from parseltongue.analysis.compatibility_checker import CompatibilityChecker

SKILLS = Path(__file__).resolve().parents[1] / "skills"


def _table_functions(text: str) -> list[str]:
    return re.findall(r"^\| `([a-z_]+)` \|", text, re.MULTILINE)


@pytest.mark.unit
def test_every_async_analyzer_the_skill_names_is_exported() -> None:
    text = (SKILLS / "python-async" / "SKILL.md").read_text(encoding="utf-8")
    names = _table_functions(text)
    assert len(names) >= 5, "the skill should table the analyzers it points at"
    missing = [n for n in names if not callable(getattr(async_analysis, n, None))]
    assert not missing, f"python-async names analyzers that do not exist: {missing}"


@pytest.mark.unit
def test_async_skill_cites_the_cli_command_that_exists() -> None:
    text = (SKILLS / "python-async" / "SKILL.md").read_text(encoding="utf-8")
    assert "parseltongue analyze-async" in text


@pytest.mark.unit
def test_packaging_skill_names_the_report_keys_the_checker_returns() -> None:
    """The skill tells readers to look for parse_floor; the checker must set it."""
    text = (SKILLS / "python-packaging" / "SKILL.md").read_text(encoding="utf-8")
    assert "check-compat" in text
    assert "`parse_floor`" in text
    report = CompatibilityChecker().check_compatibility("def (:\n", ["3.9"])
    assert "parse_floor" in report
    assert "minimum_version" in report


@pytest.mark.unit
@pytest.mark.parametrize("skill", ["python-async", "python-packaging"])
def test_skill_ships_no_dangling_module_list(skill: str) -> None:
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    front = text.split("---", 2)[1]
    on_disk = (SKILLS / skill / "modules").exists()
    assert ("modules:" in front) == on_disk
