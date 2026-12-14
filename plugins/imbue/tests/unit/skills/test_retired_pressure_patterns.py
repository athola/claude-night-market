"""The Iron Law prose and three generic skills carry checks, not pressure.

`.claude/rules/bounded-autonomy.md` retires rationalization tables,
violation acknowledgment rituals and persuasion framing. These files
carried all three. The rewrite kept the Iron Law and its concrete checks,
and these tests pin both halves: the retired patterns stay out, and the
local facts the skills exist to carry stay in.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[3]
SKILLS = PLUGIN / "skills"

RETIRED = {
    "skills/proof-of-work/modules/iron-law-enforcement.md": [
        "Violation Acknowledgment",
        "Rationalization Chain",
        "I violated the Iron Law",
    ],
    "skills/proof-of-work/modules/anti-cargo-cult.md": [
        "Understanding Gap Acknowledged",
        "I will not copy code I cannot explain",
        "Red Flag Answer",
    ],
    "skills/proof-of-work/modules/red-flags.md": [
        "Reality Check",
        "Nothing is obvious. Everything must be proven.",
    ],
    "skills/proof-of-work/SKILL.md": ["STOP, document failure first"],
    "skills/justify-playbook/SKILL.md": ["The Wise Counsel"],
    "skills/scope-guard/modules/anti-overengineering.md": [
        "Common rationalizations to block",
        "Explicitly refuse",
    ],
    "skills/latent-space-engineering/modules/emotional-framing.md": [
        "You've got this",
    ],
    "hooks/proof-enforcement.md": ["BLOCK MESSAGE", "Acknowledge the violation"],
}


@pytest.mark.unit
@pytest.mark.parametrize(("relative", "phrases"), sorted(RETIRED.items()))
def test_retired_patterns_stay_out(relative: str, phrases: list[str]) -> None:
    text = (PLUGIN / relative).read_text(encoding="utf-8")
    present = [p for p in phrases if p in text]
    assert not present, f"{relative} carries retired text: {present}"


@pytest.mark.unit
def test_iron_law_checks_survive_the_rewrite() -> None:
    """The name, the rule, and every concrete check are kept."""
    text = (SKILLS / "proof-of-work/modules/iron-law-enforcement.md").read_text()
    for kept in (
        "## Recovery from Violations",
        "Three-Pillar Coverage",
        "--cov-branch --cov-fail-under=80",
        "mutmut run",
        'validators/iron_law.py" --git-log',
        "Retrofit and Record",
    ):
        assert kept in text, kept


@pytest.mark.unit
def test_graduated_implementation_states_the_hook_numbers() -> None:
    """The table matches the constants guard_scope_ramp.py uses."""
    source = (PLUGIN / "hooks/shared/scope_ramp.py").read_text()
    skill = (SKILLS / "graduated-implementation/SKILL.md").read_text()
    start = re.search(r"^RUNG_START = (\d+)", source, re.M).group(1)
    factor = re.search(r"^RAMP_FACTOR = ([\d.]+)", source, re.M).group(1)
    cap = re.search(r"^RUNG_CAP = (\d+)", source, re.M).group(1)
    assert f"| {start} added lines |" in skill
    assert f"| {factor}x the current rung |" in skill
    assert f"| {cap} added lines |" in skill
    assert "RED 2, CRITICAL 4" in skill
    assert '"RED": 2, "CRITICAL": 4' in source


@pytest.mark.unit
def test_emotional_framing_follows_bounded_autonomy() -> None:
    text = (
        SKILLS / "latent-space-engineering/modules/emotional-framing.md"
    ).read_text()
    assert "bounded-autonomy" in text
    assert "Exit criteria anyone can check afterward" in text
