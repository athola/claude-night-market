"""Claude Code relocates its config dir with CLAUDE_CONFIG_DIR.

That is the documented variable (https://code.claude.com/docs/en/env-vars).
CLAUDE_HOME is this repository's own override. A session that relocates
with CLAUDE_CONFIG_DIR must not have its logs and history read from, or
written to, ``~/.claude``.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_PLUGIN = Path(__file__).resolve().parents[2]
for _p in (_PLUGIN / "src", _PLUGIN / "hooks", _PLUGIN / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import homeostatic_monitor  # noqa: E402 - import after path setup
from abstract import paths  # noqa: E402 - import after path setup
from insight_analyzer import build_context  # noqa: E402 - import after path setup


@pytest.fixture
def two_roots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    config_dir = tmp_path / "config-dir"
    claude_home = tmp_path / "claude-home"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("CLAUDE_HOME", str(claude_home))
    return config_dir, claude_home


def test_claude_config_dir_wins_over_claude_home(two_roots) -> None:
    config_dir, _ = two_roots
    assert paths.get_claude_home() == config_dir
    assert paths.get_log_directory() == config_dir / "skills" / "logs"


def test_claude_home_used_when_config_dir_unset(
    two_roots, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, claude_home = two_roots
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    assert paths.get_claude_home() == claude_home


def test_empty_config_dir_is_treated_as_unset(
    two_roots, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, claude_home = two_roots
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "")
    assert paths.get_claude_home() == claude_home


def test_defaults_to_dot_claude_under_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert paths.get_claude_home() == tmp_path / ".claude"


def test_homeostatic_monitor_resolves_the_same_root(two_roots) -> None:
    config_dir, _ = two_roots
    assert homeostatic_monitor.get_claude_home() == config_dir


def test_insight_analyzer_reads_history_under_config_dir(
    two_roots, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    config_dir, _ = two_roots
    skills = config_dir / "skills"
    skills.mkdir(parents=True)
    (skills / "performance_history.json").write_text('{"history": []}')

    ctx = build_context(metrics={})

    assert ctx.performance_history is not None


def test_isolation_fixture_clears_claude_config_dir() -> None:
    """The autouse fixture must hide a developer's CLAUDE_CONFIG_DIR.

    It outranks CLAUDE_HOME, so leaving it set would send test writes
    into the real store (Discussion #654).
    """
    assert "CLAUDE_CONFIG_DIR" not in os.environ
