"""The slop rule's path-scoped modules stay loadable and indexed.

The rule was split into an always-loaded core and modules under
`.claude/rules/slop/` that load through `paths:` frontmatter (ADR-0032).
A module with broken frontmatter loads never or always, and one the
core's table does not name is guidance a session cannot find when it
audits by Bash, where no path-scoped rule loads.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

RULES = Path(__file__).resolve().parent.parent / ".claude" / "rules"
CORE = RULES / "slop-scan-for-docs.md"
MODULES = sorted((RULES / "slop").glob("*.md"))
LINE_BUDGET = 150


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path.name} has no frontmatter"
    return yaml.safe_load(text.split("---\n", 2)[1])


def test_there_are_modules_to_check() -> None:
    """GIVEN the split rule
    WHEN its module directory is listed
    THEN it holds the five modules the core names
    """
    assert len(MODULES) == 5


@pytest.mark.parametrize("module", MODULES, ids=lambda p: p.name)
def test_each_module_loads_on_a_list_of_paths(module: Path) -> None:
    """GIVEN a module
    WHEN its frontmatter is parsed
    THEN `paths` is a non-empty list of glob strings, the form Claude Code
    reads (a bare string or `globs:` key is ignored)
    """
    paths = _frontmatter(module).get("paths")
    assert isinstance(paths, list) and paths
    assert all(isinstance(p, str) and p.strip() for p in paths)


@pytest.mark.parametrize("module", MODULES, ids=lambda p: p.name)
def test_the_core_names_each_module(module: Path) -> None:
    """GIVEN a module
    WHEN the core rule's table is read
    THEN it names the module, so a session can read it directly
    """
    assert f"`slop/{module.name}`" in CORE.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", [CORE, *MODULES], ids=lambda p: p.name)
def test_each_file_stays_inside_the_module_budget(path: Path) -> None:
    """GIVEN the core and each module
    WHEN their lines are counted
    THEN each is at or under 150, the modular-skills budget
    """
    assert len(path.read_text(encoding="utf-8").splitlines()) <= LINE_BUDGET


def test_the_core_loads_unconditionally() -> None:
    """GIVEN the core rule
    WHEN it is read
    THEN it carries no `paths:` scope, so every session loads it
    """
    assert not CORE.read_text(encoding="utf-8").startswith("---\n")
