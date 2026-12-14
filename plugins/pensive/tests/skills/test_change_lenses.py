"""Bug review carries seven lenses for defects that self-review missed.

Reviewers on agent-written changes found, in order of count: unhandled
combinations of state, races between events, contract collapse, claims
in logs and UI text the code never checked, nondeterministic choices,
and behavior that held for the author's mental model of a dependency
but not for its pinned source. Each lens runs only when its trigger
matches the diff, and a finding carries the evidence that makes it
checkable in one read. Lowering the bar for "find more bugs" raises
false positives with the hits. Evidence per finding is what raises
both together.

Nothing imports these documents. A deleted passage would fail
silently. Each test anchors on a clause unique to the passage it guards.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = PLUGIN_ROOT / "skills" / "bug-review-playbook"
MODULE = SKILL_DIR / "modules" / "change-lenses.md"


def _text(path: Path) -> str:
    """Collapse whitespace: an 80-column reflow must not break an anchor."""
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "lens",
    [
        "## State combinations",
        "## Event order",
        "## Nondeterministic choice",
        "## Contract collapse and unchecked claims",
        "## Pinned dependency behavior",
        "## Silent defaults and fallbacks",
        "## Sibling paths",
    ],
)
def test_each_lens_has_a_section(lens: str) -> None:
    assert lens in MODULE.read_text(encoding="utf-8")


def test_a_lens_runs_only_when_its_trigger_matches() -> None:
    assert "A lens runs only when its trigger matches the diff" in _text(MODULE)


def test_a_finding_without_its_evidence_is_not_posted() -> None:
    assert "A finding without its evidence is not posted" in _text(MODULE)


def test_no_finding_is_a_valid_outcome() -> None:
    assert "Finding nothing is a valid outcome" in _text(MODULE)


def test_step_3_points_at_the_module() -> None:
    skill = _text(SKILL_DIR / "SKILL.md")
    assert "modules/change-lenses.md" in skill
    assert "- modules/change-lenses.md" in (SKILL_DIR / "SKILL.md").read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize(
    "clause",
    [
        # A late event or a tick-only state machine, from mesh-node reviews.
        "a late event re-inserts state",
        "changes only on a periodic tick",
        # One library, two runtimes: the test passed where the app never runs.
        "the runtime the code ships on",
        # A plausible default where the value should exist or be refused.
        "turns a missing, invalid or unknown value into a plausible one",
        # A rule added on one path and missed on its siblings.
        "the same rule on its siblings",
    ],
)
def test_lessons_from_stacked_reviews_carry_their_clause(clause: str) -> None:
    assert clause in _text(MODULE)
