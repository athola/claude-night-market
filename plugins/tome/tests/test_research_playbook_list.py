"""The research playbook answers ``/tome:research-session --list``.

The command advertises ``--list``. The playbook carries the snippet
that answers it, and this test runs that snippet.
"""

from __future__ import annotations

import re
import runpy
from pathlib import Path

import pytest

from tome.session import SessionManager

PLAYBOOK = (
    Path(__file__).resolve().parents[1] / "skills" / "research-playbook" / "SKILL.md"
)


def _list_snippet() -> str:
    section = PLAYBOOK.read_text().split("### Listing and resuming sessions", 1)[1]
    match = re.search(r"```python\n(.*?)```", section, re.S)
    assert match, "the listing section has no python block"
    return match.group(1)


def test_list_prints_saved_sessions_newest_first(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Given two saved sessions, when --list runs, then both print, newest first."""
    manager = SessionManager(tmp_path)
    older = manager.create("raft consensus", "architecture", "light", ["code"])
    newer = manager.create("cache eviction", "algorithm", "light", ["code"])
    monkeypatch.chdir(tmp_path)

    snippet = tmp_path / "list_sessions.py"
    snippet.write_text(_list_snippet())
    runpy.run_path(str(snippet))

    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert newer.id in lines[0] and "cache eviction" in lines[0]
    assert older.id in lines[1] and "raft consensus" in lines[1]
