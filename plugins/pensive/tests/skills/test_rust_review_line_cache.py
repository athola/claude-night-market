"""Unit tests for the rust-review shared line cache.

Feature: Line Splitting Is Cached By Content Identity
  As a rust-review analysis mixin
  I want `_get_lines` to split file content once and reuse the result
  So that running many detection dimensions over one file does not
    re-split the whole file on every dimension.
"""

from __future__ import annotations

import re

import pytest

from pensive.skills.rust_review import RustReviewSkill
from pensive.skills.rust_review.line_cache import LineCacheMixin


@pytest.mark.unit
class TestLineCacheMixin:
    """Detector base: _get_lines caches by content identity."""

    def setup_method(self) -> None:
        self.cache = LineCacheMixin()

    def test_splits_content_into_lines(self) -> None:
        """The lines returned are `content.splitlines()`."""
        content = "a\nb\nc\n"
        assert self.cache._get_lines(content) == ["a", "b", "c"]

    def test_same_content_returns_cached_object(self) -> None:
        """A second call with the same object reuses the cached list."""
        content = "x\ny\n"
        first = self.cache._get_lines(content)
        second = self.cache._get_lines(content)
        assert first is second

    def test_new_content_resplits(self) -> None:
        """Different content invalidates the cache and re-splits."""
        first = self.cache._get_lines("one\ntwo\n")
        second = self.cache._get_lines("three\nfour\n")
        assert first is not second
        assert second == ["three", "four"]

    def test_equal_value_distinct_identity_resplits(self) -> None:
        """Equal-value content from a distinct object re-splits.

        The cache keys on identity (``is``), so a string equal by value but
        not by identity is treated as new. This pins the identity-vs-value
        consequence: a maintainer cannot silently flip the key to ``==``
        (which would change behavior) without this test failing.
        """
        literal = "alpha\n"
        # Build an equal-value string via a non-literal path so CPython does
        # not intern it to the same object as the literal above.
        rebuilt = "".join(["alph", "a", "\n"])
        assert literal == rebuilt  # sanity: equal by value
        assert literal is not rebuilt  # sanity: distinct by identity
        first = self.cache._get_lines(literal)
        second = self.cache._get_lines(rebuilt)
        assert first is not second
        assert second == ["alpha"]

    def test_empty_content_yields_no_lines(self) -> None:
        """Empty content splits to an empty list, not a crash."""
        assert self.cache._get_lines("") == []

    def test_instances_do_not_share_cache(self) -> None:
        """The cache is per-instance, not shared via the class. The default
        is the None sentinel (no shared mutable list), so an untouched
        instance never sees another instance's lines.
        """
        a = LineCacheMixin()
        b = LineCacheMixin()
        a._get_lines("aaa\n")
        assert b._cached_lines is None


@pytest.mark.unit
class TestRustReviewSkillUsesSharedCache:
    """RustReviewSkill inherits _get_lines from the shared base."""

    def test_skill_has_get_lines(self) -> None:
        skill = RustReviewSkill()
        assert isinstance(skill, LineCacheMixin)
        assert skill._get_lines("p\nq\n") == ["p", "q"]


@pytest.mark.unit
class TestScanLines:
    """Detector base: _scan_lines reports the first matching rule per group."""

    def setup_method(self) -> None:
        self.cache = LineCacheMixin()

    def test_first_rule_in_a_group_wins(self) -> None:
        """Two rules in one group matching a line yield one finding."""
        group = (
            (re.compile("a"), "first", "rec-a", "lint-a"),
            (re.compile("ab"), "second", "rec-b", "lint-b"),
        )
        assert self.cache._scan_lines("ab\n", (), (group,)) == [
            {
                "line": 1,
                "type": "first",
                "recommendation": "rec-a",
                "clippy_lint": "lint-a",
            }
        ]

    def test_each_group_reports_independently_in_order(self) -> None:
        """Separate groups on one line each report, in group order."""
        groups = (
            ((re.compile("x"), "x", "rx", "lx"),),
            ((re.compile("y"), "y", "ry", "ly"),),
        )
        found = self.cache._scan_lines("y\nxy\n", (), groups)
        assert [(f["line"], f["type"]) for f in found] == [
            (1, "y"),
            (2, "x"),
            (2, "y"),
        ]

    def test_excluded_lines_are_skipped(self) -> None:
        """A line matching any exclusion produces no finding."""
        group = ((re.compile("bad"), "bad", "r", "l"),)
        found = self.cache._scan_lines(
            "// bad\nbad\n", (re.compile(r"^\s*//"),), (group,)
        )
        assert [f["line"] for f in found] == [2]
