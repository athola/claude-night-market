"""Consolidation keeps one copy, so the removed copy must match it.

A Hypothesis comparison of old and new code caught refactor mutants that
other checks passed (docs/knowledge-corpus/formal-verification.md).
"""

from __future__ import annotations

from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
UNBLOAT = PLUGIN / "commands" / "unbloat.md"
ELEGANT = PLUGIN / "skills" / "elegant-code" / "SKILL.md"


def _prose(path: Path) -> str:
    return " ".join(path.read_text().split())


def test_unbloat_verifies_a_consolidation_against_the_removed_copy() -> None:
    """GIVEN a CONSOLIDATE finding that keeps one of two implementations.

    WHEN unbloat verifies the change
    THEN it compares the removed copy with the kept one via Guard 7
    """
    text = _prose(UNBLOAT)
    assert "verifier-integrity.md" in text
    assert "removed copy against the kept one" in text


def test_elegant_code_treats_the_old_version_as_the_spec_for_a_rewrite() -> None:
    """GIVEN a ladder step that rewrites code rather than deleting it.

    WHEN the skill lists its verification hooks
    THEN it runs the differential guard and expects no differing input
    """
    text = _prose(ELEGANT)
    assert "verifier-integrity.md" in text
    assert "expect no differing input" in text
