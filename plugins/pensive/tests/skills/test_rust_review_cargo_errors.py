"""Cargo.toml reads that fail on IO return an empty audit (PEN-009).

A missing or unreadable manifest is an ordinary state of a crate under
review. Any other error is a bug in the audit and must propagate.
"""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from pensive.skills.rust_review.cargo import CargoBuildMixin


class TestPen009CargoExceptionNarrowing:
    """analyze_dependencies returns empty dict on IO errors (PEN-009)."""

    def _mixin(self):
        return CargoBuildMixin()

    def test_file_not_found_returns_empty(self):
        ctx = Mock()
        ctx.get_file_content.side_effect = FileNotFoundError("no file")
        result = self._mixin().analyze_dependencies(ctx)
        assert result == {
            "dependencies": [],
            "version_issues": [],
            "security_concerns": [],
            "feature_analysis": [],
        }

    def test_oserror_returns_empty(self):
        ctx = Mock()
        ctx.get_file_content.side_effect = OSError("io")
        result = self._mixin().analyze_dependencies(ctx)
        assert result["dependencies"] == []

    def test_attribute_error_returns_empty(self):
        ctx = Mock()
        ctx.get_file_content.side_effect = AttributeError("attr")
        result = self._mixin().analyze_dependencies(ctx)
        assert result["dependencies"] == []

    def test_runtime_error_propagates(self):
        ctx = Mock()
        ctx.get_file_content.side_effect = RuntimeError("unexpected")
        with pytest.raises(RuntimeError):
            self._mixin().analyze_dependencies(ctx)
