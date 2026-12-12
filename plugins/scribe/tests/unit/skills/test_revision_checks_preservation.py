"""The skills that revise a draft run the preservation check after it.

ADR-0032 holds numbers, code, links and sources as drafted through the
fix pass. ``scribe.preservation`` checks that, but only where a skill
tells the session to copy the draft first and compare afterward.
"""

from __future__ import annotations

from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[3] / "skills"


@pytest.mark.unit
@pytest.mark.parametrize("skill", ["doc-generator", "voice-generate-playbook"])
def test_the_revision_step_runs_the_preservation_check(skill: str) -> None:
    """GIVEN a skill whose fix pass rewrites flagged spans
    WHEN its SKILL.md is read
    THEN it copies the draft and runs scribe.preservation on both versions
    """
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    assert "scribe.preservation" in text
    assert "copy" in text.lower() or "cp " in text


@pytest.mark.unit
def test_voice_drift_is_a_report_not_another_rewrite() -> None:
    """GIVEN voice-generate's post-generation steps
    WHEN they name the voice-drift report
    THEN they say a flag is not a cue to rewrite again
    """
    text = (SKILLS / "voice-generate-playbook" / "SKILL.md").read_text(encoding="utf-8")
    step = text[text.index("scribe.voice_drift") :][:400]
    assert "Do not rewrite again" in step


def test_the_preservation_command_runs_from_an_installed_plugin() -> None:
    """An installed plugin has no plugins/scribe under the user's project.

    The command reaches the module through the plugin root, the way the
    tome and minister skills reach theirs.
    """
    text = (SKILLS / "doc-generator" / "SKILL.md").read_text()
    assert "cd plugins/scribe" not in text
    assert (
        'PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src" python3 -m scribe.preservation' in text
    )
