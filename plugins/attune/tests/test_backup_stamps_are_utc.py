"""Backup names are stamped in UTC.

Local time let two machines, or one machine across a DST change, write
the same backup name for different moments. Both stamps read the clock
through their module's ``datetime`` name, so a fake records which time
zone each one asked for.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import attune_init
import attune_upgrade


class _RecordingClock:
    """Stand-in for ``datetime`` that records the ``tz`` passed to now()."""

    def __init__(self) -> None:
        self.tz_seen: list[object] = []

    def now(self, tz: timezone | None = None) -> datetime:
        self.tz_seen.append(tz)
        return datetime(2026, 3, 8, 7, 30, 0, 123456, tzinfo=tz)


@pytest.mark.unit
class TestBackupStampsAreUtc:
    """Feature: every attune backup name is stamped in UTC."""

    def test_init_backup_directory_is_stamped_in_utc(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        GIVEN an existing file and copy_templates run with backup=True
        WHEN the backup directory is named
        THEN the clock is read in UTC and the stamp names the directory
        """
        templates_root = tmp_path / "templates"
        (templates_root / "python").mkdir(parents=True)
        (templates_root / "python" / "a.txt.template").write_text("new")
        project = tmp_path / "project"
        project.mkdir()
        (project / "a.txt").write_text("old")
        clock = _RecordingClock()
        monkeypatch.setattr(attune_init, "datetime", clock)

        attune_init.copy_templates(
            language="python",
            project_path=project,
            variables={},
            templates_root=templates_root,
            force=True,
            backup=True,
        )

        assert clock.tz_seen == [timezone.utc]
        assert (project / ".backup" / "20260308_073000").is_dir()

    def test_upgrade_backup_name_is_stamped_in_utc(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        GIVEN a file whose plain .bak name is already taken
        WHEN the upgrader picks a backup name
        THEN the clock is read in UTC and the stamp ends the name
        """
        target = tmp_path / "pyproject.toml"
        target.write_text("x")
        (tmp_path / "pyproject.toml.bak").write_text("earlier backup")
        clock = _RecordingClock()
        monkeypatch.setattr(attune_upgrade, "datetime", clock)

        backup = attune_upgrade._unused_backup_path(target)

        assert clock.tz_seen == [timezone.utc]
        assert backup.name == "pyproject.toml.bak.20260308T073000123456"
