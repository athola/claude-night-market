"""Refinement claims no behavior change, so it must check that claim.

A Hypothesis comparison of old and new code caught refactor mutants that
other checks passed (docs/knowledge-corpus/formal-verification.md).
"""

from __future__ import annotations

from pathlib import Path

SKILL = Path(__file__).resolve().parents[2] / "skills" / "code-refinement" / "SKILL.md"


def test_refinement_execution_checks_new_code_against_old() -> None:
    """GIVEN a refinement that rewrites a function which still has its old version.

    WHEN the skill executes a finding
    THEN it points at the differential guard and expects no differing input
    """
    text = " ".join(SKILL.read_text().split())
    assert "proof-of-work/modules/verifier-integrity.md" in text
    assert "Guard 7" in text
    assert "the differing set must be empty" in text
