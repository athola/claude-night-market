"""Anchor tests for rust-review guidance that has no detector.

Each lesson came from a real review and a regex cannot find it reliably,
so it lives as reviewer guidance. Each assertion anchors on a clause
unique to its passage: deleting the passage turns the test red.
"""

from __future__ import annotations

from pathlib import Path

import pytest

MODULES = (
    Path(__file__).resolve().parent.parent.parent
    / "skills"
    / "rust-review-playbook"
    / "modules"
)


@pytest.mark.unit
class TestReviewLessons:
    def test_validation_runs_before_the_first_side_effect(self) -> None:
        """A check that fails after a write leaves the write in place."""
        text = (MODULES / "error-handling.md").read_text()
        assert "before the first side effect" in text

    def test_one_failure_maps_to_one_error_variant(self) -> None:
        """Two entry points rejecting the same input share a variant."""
        text = (MODULES / "error-handling.md").read_text()
        assert "widen the existing variant" in text

    def test_constant_aliases_are_flagged(self) -> None:
        """`impl Config { const MAX: usize = protocol::MAX; }` is two names."""
        text = (MODULES / "duplicate-validators.md").read_text()
        assert "two names for one value" in text

    def test_test_only_imports_go_at_the_top_of_mod_tests(self) -> None:
        text = (MODULES / "absolute-paths.md").read_text()
        assert "top of `mod tests`" in text
