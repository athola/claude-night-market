"""Rust and test-review checks that recent stacked reviews needed.

A database read that fell back to zero let a check pass on error. A
configured duration of zero panicked the timer it reached. A guard test
was called proof because it failed on revert, and a revert result was
reported that was only reasoned. Nothing imports these documents, so each
test anchors on a clause unique to the passage it guards.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
RUST = PLUGIN_ROOT / "skills" / "rust-review-playbook" / "modules"
TEST_REVIEW = PLUGIN_ROOT / "skills" / "test-review-playbook" / "SKILL.md"


def _text(path: Path) -> str:
    """Collapse whitespace and case so a reflow cannot break an anchor."""
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8")).lower()


@pytest.mark.parametrize(
    ("module", "clause"),
    [
        ("silent-returns.md", "fails open"),
        ("error-handling.md", "panics on a zero period"),
    ],
)
def test_rust_module_carries_the_clause(module: str, clause: str) -> None:
    assert clause in _text(RUST / module)


@pytest.mark.parametrize(
    "clause",
    [
        "passes on revert is a signal",
        "mutate the guarded code",
        "say whether the revert was run or reasoned",
    ],
)
def test_test_review_carries_the_clause(clause: str) -> None:
    assert clause in _text(TEST_REVIEW)
