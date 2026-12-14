"""Regression tests from the bug review of conserve scripts."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from agent_memory import MemoryManager


@pytest.mark.unit
def test_archive_to_cold_keeps_earlier_archive_for_same_period(tmp_path: Path) -> None:
    """A second archive in the same period must not erase the first."""
    manager = MemoryManager(tmp_path / "agent-x")
    manager.init()

    manager.archive_to_cold("2026-03", "first summary")
    manager.archive_to_cold("2026-03", "second summary")

    archived = (tmp_path / "agent-x" / "archive" / "2026-03.md").read_text()
    assert "first summary" in archived
    assert "second summary" in archived


@pytest.mark.parametrize("bad", ["../../escaped", "a/b", "..", ""])
def test_topic_name_with_parent_segments_is_refused(tmp_path: Path, bad: str) -> None:
    """A `../` topic or period wrote outside the agent's tier directories."""
    manager = MemoryManager(tmp_path / "agent-x")
    with pytest.raises(ValueError, match="file name"):
        manager.write_warm_topic(bad, "x")
    with pytest.raises(ValueError, match="file name"):
        manager.archive_to_cold(bad, "x")
    assert not (tmp_path / "escaped.md").exists()
