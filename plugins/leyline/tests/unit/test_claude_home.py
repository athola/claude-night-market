"""leyline's default stores follow the Claude home a session uses.

Claude Code relocates its config dir with CLAUDE_CONFIG_DIR
(https://code.claude.com/docs/en/env-vars). CLAUDE_HOME is this
repository's own override. Every test points HOME at tmp_path so none
can create directories in the real ``~/.claude``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from leyline.plugin_data import claude_home
from leyline.quota_tracker import QuotaTracker
from leyline.usage_logger import UsageLogger


@pytest.fixture
def roots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_HOME", raising=False)
    return {
        "home": home,
        "config_dir": tmp_path / "config-dir",
        "claude_home": tmp_path / "claude-home",
    }


def test_claude_config_dir_wins_over_claude_home(roots, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(roots["config_dir"]))
    monkeypatch.setenv("CLAUDE_HOME", str(roots["claude_home"]))
    assert claude_home() == roots["config_dir"]


def test_claude_home_used_when_config_dir_unset(roots, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_HOME", str(roots["claude_home"]))
    assert claude_home() == roots["claude_home"]


def test_empty_values_count_as_unset(roots, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "")
    monkeypatch.setenv("CLAUDE_HOME", "")
    assert claude_home() == roots["home"] / ".claude"


def test_usage_logger_default_store_under_config_dir(roots, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(roots["config_dir"]))
    logger = UsageLogger(service="svc")
    assert logger.storage_dir == roots["config_dir"] / "leyline" / "usage"


def test_quota_tracker_default_store_under_config_dir(roots, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(roots["config_dir"]))
    tracker = QuotaTracker(service="svc")
    assert tracker.storage_dir == roots["config_dir"] / "leyline" / "quota"
