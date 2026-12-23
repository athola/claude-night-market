"""A skill's routing lists name each case once.

"When To Use" and "When NOT To Use" are read by the model to decide whether
a skill applies. Seven skills carried their "When NOT To Use" items twice,
the residue of a bulk edit that pasted the block a second time. A repeat
adds no routing information and costs context on every load.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SKILLS = sorted(
    [
        *_ROOT.glob("plugins/*/skills/*/SKILL.md"),
        *_ROOT.glob(".claude/skills/*/SKILL.md"),
    ]
)
_SECTION = re.compile(
    r"^## (When (?:NOT )?To Use)\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL
)
_ITEM = re.compile(r"^- .*\n(?:  .*\n)*", re.MULTILINE)


def _repeats(text: str) -> list[str]:
    found = []
    for section in _SECTION.finditer(text):
        seen: set[str] = set()
        for item in _ITEM.findall(section.group(2)):
            key = " ".join(item.split())
            if key in seen:
                found.append(f"{section.group(1)}: {key}")
            seen.add(key)
    return found


def test_skills_are_found() -> None:
    """Given the repository, the skill files are discovered."""
    assert len(_SKILLS) > 100


@pytest.mark.parametrize("skill", _SKILLS, ids=lambda p: str(p.relative_to(_ROOT)))
def test_routing_section_names_each_case_once(skill: Path) -> None:
    """Given a skill, no item repeats within its When/When NOT sections."""
    assert _repeats(skill.read_text()) == []
