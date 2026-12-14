"""error-patterns stays inside the trust boundary the invariants rule draws.

The skill used to classify an unmatched error as retryable by default and
shipped a generic ``execute_with_degradation`` helper that returned a
partial result without saying so. Both are the silent fallbacks
``.claude/rules/prefer-invariants-over-fallbacks.md`` forbids. These tests
anchor on the clauses that replaced them, so a revert fails.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[5]
SKILL = REPO / "plugins" / "leyline" / "skills" / "error-patterns" / "SKILL.md"


@pytest.fixture
def skill_text() -> str:
    return " ".join(SKILL.read_text(encoding="utf-8").split())


@pytest.mark.unit
def test_scopes_defensive_handling_to_trust_boundaries(skill_text: str) -> None:
    """The principle travels inline: a marketplace install has no .claude/rules."""
    assert "Defensive handling belongs at those boundaries" in skill_text
    assert ".claude/rules/" not in skill_text


@pytest.mark.unit
def test_unmatched_errors_are_not_retried_by_default(skill_text: str) -> None:
    assert "Treat it as Permanent" in skill_text
    assert "assume retryable" not in skill_text.lower()


@pytest.mark.unit
def test_internal_exceptions_propagate(skill_text: str) -> None:
    assert "An exception raised by your own code: propagate it" in skill_text


@pytest.mark.unit
def test_degraded_results_say_they_are_degraded(skill_text: str) -> None:
    assert "Report a degraded result as degraded" in skill_text
    assert "names the provider used and what was skipped" in skill_text


@pytest.mark.unit
def test_every_skill_reference_resolves(skill_text: str) -> None:
    refs = set(re.findall(r"Skill\((\w[\w-]*):([\w-]+)\)", skill_text))
    assert refs
    missing = [
        f"{plugin}:{name}"
        for plugin, name in refs
        if not (REPO / "plugins" / plugin / "skills" / name / "SKILL.md").is_file()
    ]
    assert not missing, f"dangling Skill() references: {missing}"
