"""The CLI behind /review-room list, stats and export.

The command documents those subcommands. Without a back end the model
had to read the project palace JSON by hand and count entries itself.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from memory_palace.project_palace import ProjectPalaceManager, ReviewEntry

CLI = Path(__file__).resolve().parents[1] / "scripts" / "memory_palace_cli.py"


@pytest.fixture
def palace(tmp_path: Path) -> tuple[Path, str]:
    """Build a palaces dir holding one project palace with one decision."""
    palaces_dir = tmp_path / "palaces"
    palaces_dir.mkdir()
    manager = ProjectPalaceManager(None, str(palaces_dir))
    created = manager.get_or_create_project_palace("acme/api")
    manager.add_review_entry(
        created["id"],
        ReviewEntry(
            source_pr="#42 - Add authentication",
            title="JWT over sessions",
            room_type="decisions",
            content={"decision": "Chose JWT tokens for stateless scaling"},
            tags=["auth"],
        ),
    )
    return palaces_dir, created["id"]


def _run(palaces_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PALACES_DIR": str(palaces_dir)}
    return subprocess.run(
        [sys.executable, str(CLI), "review-room", *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=60,
    )


def test_palaces_lists_each_project_palace(palace: tuple[Path, str]) -> None:
    """Given one project palace, when listed, then its id and counts print."""
    palaces_dir, palace_id = palace
    result = _run(palaces_dir, "palaces")
    assert result.returncode == 0, result.stderr
    (row,) = json.loads(result.stdout)
    assert row["id"] == palace_id
    assert row["name"] == "acme/api"


def test_stats_counts_entries_by_room(palace: tuple[Path, str]) -> None:
    """Given one decision, when stats run, then the decisions room counts it."""
    palaces_dir, palace_id = palace
    result = _run(palaces_dir, "stats", "--palace", palace_id)
    assert result.returncode == 0, result.stderr
    stats = json.loads(result.stdout)
    assert stats["total_entries"] == 1
    assert stats["by_room"]["decisions"] == 1
    assert stats["top_tags"] == {"auth": 1}


def test_export_renders_entries_as_markdown(palace: tuple[Path, str]) -> None:
    """Given one decision, when exported, then it renders with its decision."""
    palaces_dir, palace_id = palace
    result = _run(palaces_dir, "export", "--palace", palace_id)
    assert result.returncode == 0, result.stderr
    assert "## JWT over sessions" in result.stdout
    assert "Chose JWT tokens for stateless scaling" in result.stdout
    assert "palace_location: review-chamber/decisions\n" in result.stdout


def test_unknown_palace_fails_loudly(palace: tuple[Path, str]) -> None:
    """Given an id with no palace, when stats run, then the exit status is 1."""
    palaces_dir, _ = palace
    result = _run(palaces_dir, "stats", "--palace", "nope")
    assert result.returncode == 1
    assert "nope" in result.stdout + result.stderr
