"""The voice and doc skills keep the ban list out of the drafting prompt.

ADR-0032: a ban list in the context that drafts costs content (arXiv
2604.13006), so bans are applied to the draft afterward. These tests pin
the wiring the war-room review found broken on 2026-11-29: the bans
reached the prompt through the profile file, the preserve list was never
loaded, and three files still offered parentheses for an em dash.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

SCRIBE = Path(__file__).resolve().parents[3]
SKILLS = SCRIBE / "skills"
VOICE_GENERATE = SKILLS / "voice-generate-playbook" / "SKILL.md"
VOICE_EXTRACT = SKILLS / "voice-extract-playbook" / "SKILL.md"


def _section(path: Path, start: str, end: str) -> str:
    text = path.read_text(encoding="utf-8")
    return text[text.index(start) : text.index(end, text.index(start))]


@pytest.mark.unit
def test_the_generation_prompt_carries_no_ban_list() -> None:
    """GIVEN voice-generate's Step 4 prompt template
    WHEN it is read
    THEN it names no banned list for the model to avoid
    """
    prompt = _section(VOICE_GENERATE, "## Step 4", "## Step 5")
    assert not re.search(r"banned|never use", prompt, re.I)


@pytest.mark.unit
def test_the_profile_pasted_into_the_prompt_holds_no_bans() -> None:
    """GIVEN the extraction.md template that Step 4 pastes whole
    WHEN it is read
    THEN its bans and preserve list live in their own files instead
    """
    template = _section(VOICE_EXTRACT, "## Step 5: Write Profile", "## Exit Criteria")
    extraction = template[: template.index("```", template.index("```markdown") + 3)]
    assert "## Banned Phrases" not in extraction
    assert "## Preserve" not in extraction
    assert "## Exemplars" in extraction
    assert "banned-phrases.md" in template
    assert "preserve.md" in template


@pytest.mark.unit
def test_the_cleanup_pass_reads_the_preserve_list_and_shipped_audit() -> None:
    """GIVEN voice-generate's post-generation step
    WHEN it is read
    THEN it loads preserve.md and audits through the shipped skill
    """
    step5 = _section(VOICE_GENERATE, "## Step 5", "## Model Routing")
    assert "preserve.md" in step5
    assert "Skill(scribe:slop-detector)" in step5


_EM_DASH_FIX_FILES = [
    SKILLS / "voice-generate-playbook" / "modules" / "generation-pipeline.md",
    SKILLS / "voice-review-playbook" / "SKILL.md",
    SCRIBE / "agents" / "prose-reviewer.md",
    VOICE_GENERATE,
    SKILLS / "doc-generator" / "SKILL.md",
]


@pytest.mark.unit
@pytest.mark.parametrize("path", _EM_DASH_FIX_FILES, ids=lambda p: p.name)
def test_no_fix_swaps_an_em_dash_for_parentheses(path: Path) -> None:
    """GIVEN a file that tells a model how to fix an em dash
    WHEN its em dash lines are read
    THEN none offers parentheses, the substitute unslop's rule 13 bans
    """
    for line in path.read_text(encoding="utf-8").splitlines():
        if re.search(r"em.dash", line, re.I) and not re.search(
            r"\bnot\b|\bno\b|instead of", line, re.I
        ):
            assert "parenthes" not in line.lower(), line


@pytest.mark.unit
def test_the_pipeline_em_dash_rules_offer_no_parentheses() -> None:
    """GIVEN the generation pipeline's auto-fix block, whose em dash rules
    sit on the lines under their heading
    WHEN it is read
    THEN no rule there swaps in parentheses
    """
    pipeline = _EM_DASH_FIX_FILES[0].read_text(encoding="utf-8")
    assert "use parentheses" not in pipeline.lower()
