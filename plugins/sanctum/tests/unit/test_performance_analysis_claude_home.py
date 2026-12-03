"""PerformanceAnalyzer reads skill logs from the Claude home in use.

Claude Code relocates its config dir with CLAUDE_CONFIG_DIR
(https://code.claude.com/docs/en/env-vars). CLAUDE_HOME is this
repository's own override, and abstract writes the logs under the
same lookup.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from update_plugins_modules.performance_analysis import PerformanceAnalyzer


@pytest.fixture
def roots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_HOME", raising=False)
    return {
        "home": home,
        "config_dir": tmp_path / "config-dir",
        "claude_home": tmp_path / "claude-home",
    }


def test_config_dir_wins_over_claude_home(roots, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(roots["config_dir"]))
    monkeypatch.setenv("CLAUDE_HOME", str(roots["claude_home"]))
    assert PerformanceAnalyzer().log_dir == roots["config_dir"] / "skills" / "logs"


def test_claude_home_used_when_config_dir_unset(roots, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_HOME", str(roots["claude_home"]))
    assert PerformanceAnalyzer().log_dir == roots["claude_home"] / "skills" / "logs"


def test_empty_values_fall_back_to_dot_claude(roots, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "")
    monkeypatch.setenv("CLAUDE_HOME", "")
    expected = roots["home"] / ".claude" / "skills" / "logs"
    assert PerformanceAnalyzer().log_dir == expected


def test_explicit_log_dir_still_wins(roots, monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(roots["config_dir"]))
    assert PerformanceAnalyzer(log_dir=tmp_path).log_dir == tmp_path
