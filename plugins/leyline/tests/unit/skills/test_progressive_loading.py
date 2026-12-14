"""progressive-loading states the checks the repository runs, and they must agree.

The skill used to carry a budget table that disagreed with
``validate_budget.py`` (a 2% share and 16,000 characters against a 90,000
budget and a 160-character cap). These tests read the numbers and paths the
skill cites from the scripts themselves, so the next drift turns a test red.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[5]
SKILL = REPO / "plugins" / "leyline" / "skills" / "progressive-loading" / "SKILL.md"


@pytest.fixture
def skill_text() -> str:
    return SKILL.read_text(encoding="utf-8")


def _constant(script: str, name: str) -> int:
    text = (REPO / script).read_text(encoding="utf-8")
    match = re.search(rf"^\s*{name}\s*=\s*(\d+)", text, re.MULTILINE)
    assert match, f"{name} no longer defined in {script}"
    return int(match.group(1))


@pytest.mark.unit
def test_every_cited_path_exists(skill_text: str) -> None:
    cited = set(
        re.findall(r"`((?:plugins|scripts|tests)/[\w./-]+\.(?:py|json))`", skill_text)
    )
    assert cited, "the skill should cite the scripts that enforce the contract"
    missing = sorted(p for p in cited if not (REPO / p).exists())
    assert not missing, f"skill cites paths that do not exist: {missing}"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("script", "name"),
    [
        ("plugins/abstract/scripts/skill_validator.py", "MAX_ESTIMATED_TOKENS"),
        ("plugins/abstract/scripts/skill_validator.py", "MAX_MODULE_LINES"),
    ],
)
def test_stated_validator_limits_match_the_validator(
    skill_text: str, script: str, name: str
) -> None:
    assert f"{name} = {_constant(script, name)}" in skill_text


@pytest.mark.unit
def test_stated_description_cap_matches_validate_budget(skill_text: str) -> None:
    cap = _constant("plugins/abstract/scripts/validate_budget.py", "DESCRIPTION_MAX")
    assert f"description over {cap} characters" in skill_text


@pytest.mark.unit
def test_authoring_is_routed_to_modular_skills(skill_text: str) -> None:
    assert "Skill(abstract:modular-skills)" in skill_text
    assert (REPO / "plugins" / "abstract" / "skills" / "modular-skills").is_dir()


@pytest.mark.unit
def test_no_module_is_claimed_without_a_file(skill_text: str) -> None:
    """The hub ships no modules, so it must not list or name any."""
    front = skill_text.split("---", 2)[1]
    assert "modules:" not in front
    assert not (SKILL.parent / "modules").exists()
