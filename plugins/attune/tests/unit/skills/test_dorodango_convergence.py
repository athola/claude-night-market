"""Dorodango converges on records and can un-converge (ADR-0025)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

_SKILL_DIR = Path(__file__).resolve().parents[3] / "skills" / "dorodango"


@pytest.fixture(scope="module")
def skill_text() -> str:
    """The dorodango SKILL.md text."""
    return (_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")


def test_clarity_and_consistency_are_bound_to_exit_codes(skill_text: str) -> None:
    """A reviewer's '0 issues' alone no longer converges a dimension."""
    assert "linter and formatter exit codes" in skill_text
    assert "irreversible" not in skill_text


def test_a_regression_un_converges_its_dimension(skill_text: str) -> None:
    """A later regression reopens a converged dimension in both files."""
    assert "un-converges" in skill_text
    passes = (_SKILL_DIR / "modules" / "pass-definitions.md").read_text(
        encoding="utf-8"
    )
    assert "un-converge correctness" in passes


def test_example_state_obeys_the_convergence_rule(skill_text: str) -> None:
    """Every dimension the example marks converged has all its exit codes at 0.

    The example is what a session copies, so an example that converges a
    dimension without its exit codes teaches the state the rule forbids.
    """
    block = re.search(r"```json\n(.*?)\n```", skill_text, re.S)
    assert block, "state example missing"
    state = json.loads(block.group(1))
    last = {p["type"]: p for p in state["passes"]}
    assert state["converged_dimensions"], "example converges nothing"
    for dimension in state["converged_dimensions"]:
        codes = last[dimension].get("exit_codes")
        assert codes, f"{dimension} converged without exit codes"
        assert all(code == 0 for code in codes.values()), dimension
        assert last[dimension]["issues_found"] == 0, dimension
