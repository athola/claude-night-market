"""An agent with no ``Skill()`` loader can find every skill the loop names.

The summon playbook gives such an agent a rule that turns
``Skill(plugin:name)`` into a file. These tests apply the rule to each
reference in the two playbooks that agent reads.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SUMMON = PLUGIN_ROOT / "skills" / "summon-playbook" / "SKILL.md"
QUALITY = PLUGIN_ROOT / "skills" / "quality-gate" / "SKILL.md"

REFERENCES = sorted(
    {
        match
        for playbook in (SUMMON, QUALITY)
        for match in re.findall(
            r"\b((?:attune|conjure|conserve|egregore|imbue|leyline|pensive|sanctum)"
            r":[a-z][a-z-]+)\b",
            playbook.read_text(),
        )
    }
    # Dispatched as a Claude Code agent, not read as a file.
    - {"egregore:orchestrator"}
)


@pytest.mark.parametrize("reference", REFERENCES)
def test_the_rule_resolves_the_reference(reference: str) -> None:
    plugin, name = reference.split(":")
    root = PLUGIN_ROOT / ".." / plugin
    assert any(
        (root / candidate).is_file()
        for candidate in (
            f"skills/{name}/SKILL.md",
            f"skills/{name}-playbook/SKILL.md",
            f"commands/{name}.md",
        )
    ), reference


def test_the_rule_starts_from_the_plugin_and_names_the_playbook() -> None:
    """A path from the repository root resolves only when that is the cwd."""
    text = SUMMON.read_text()
    assert "`plugins/<plugin>/skills/<name>/SKILL.md`" not in text
    assert "`${CLAUDE_PLUGIN_ROOT}/../<plugin>`" in text
    assert "`${CLAUDE_PLUGIN_ROOT}/../../<plugin>/<version>`" in text
    assert "`unified-review-playbook`" in text
