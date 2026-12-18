"""Every diagram skill that renders through the Mermaid Chart MCP says what to
do when that MCP is not connected.

The MCP is a claude.ai connector that needs authorization, so a session
often has no such tool. A skill whose only render step calls it leaves the
user with nothing; the Mermaid source is still the deliverable.
"""

from __future__ import annotations

from pathlib import Path

import pytest

_SKILLS = Path(__file__).parents[3] / "skills"
_MCP_TOOL = "mcp__claude_ai_Mermaid_Chart__validate_and_render_mermaid_diagram"

_RENDERING_SKILLS = sorted(
    p.parent.name for p in _SKILLS.glob("*/SKILL.md") if _MCP_TOOL in p.read_text()
)


def test_the_render_skills_are_found() -> None:
    """Given the skills tree, the MCP-rendering skills are discovered."""
    assert len(_RENDERING_SKILLS) >= 5


@pytest.mark.parametrize("skill", _RENDERING_SKILLS)
def test_skill_states_the_not_connected_path(skill: str) -> None:
    """Given an MCP-rendering skill, it presents the source when the MCP is absent."""
    text = (_SKILLS / skill / "SKILL.md").read_text()
    assert "not connected" in text, skill
    assert "the MCP was unavailable" in text, skill
