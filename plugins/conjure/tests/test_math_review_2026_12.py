"""Regression test for the December 2026 math review of conjure's quota tracker."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from quota_tracker import GeminiQuotaTracker


def test_heuristic_estimate_counts_file_overhead_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AB-M3: estimate_file_tokens already carries the per-file overhead."""
    monkeypatch.setenv("HOME", str(tmp_path))
    source = tmp_path / "one.py"
    source.write_text("x = 1\n")
    tracker = GeminiQuotaTracker()

    estimate = tracker._estimate_with_heuristic([source], 0)

    assert estimate == tracker.estimate_file_tokens(source)
