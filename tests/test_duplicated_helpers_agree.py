"""Helpers copied between plugins must keep answering the same way.

Plugin isolation (ADR 0001) forbids a cross-plugin import, so a few
small helpers exist in two plugins. ``scripts/sync_vendored.py`` keeps
whole vendored modules equal, but these are single functions inside
larger files. The copies differ in their annotations, so they are
compared by behavior: when Cursor's payload or Claude Code's config
variables change and one copy is patched, this test names the other.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGINS = REPO_ROOT / "plugins"


@contextmanager
def _on_path(directory: Path) -> Iterator[None]:
    """Let a hook import the siblings it imports at module level."""
    sys.path.insert(0, str(directory))
    try:
        yield
    finally:
        sys.path.remove(str(directory))


def _load(path: Path) -> ModuleType:
    name = f"_helper_copy_{path.parent.name}_{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with _on_path(path.parent):
        spec.loader.exec_module(module)
    return module


def _cursor_copies() -> list[Callable[[Any], Any]]:
    return [
        _load(PLUGINS / "abstract/hooks/shared/hook_io.py")._cursor_tool_response,
        _load(PLUGINS / "sanctum/hooks/deferred_item_watcher.py")._cursor_tool_response,
    ]


@pytest.mark.parametrize(
    "tool_output",
    [
        '{"exitCode": 0, "stdout": "done"}',
        '{"output": "raw"}',
        "plain text, not JSON",
        '"a JSON string"',
        "[1, 2]",
        "",
        {"already": "parsed"},
        None,
    ],
    ids=[
        "json-object",
        "output-key",
        "text",
        "json-string",
        "json-list",
        "empty",
        "dict",
        "none",
    ],
)
def test_both_cursor_payload_shims_map_tool_output_alike(tool_output: Any) -> None:
    first, second = _cursor_copies()
    assert first(tool_output) == second(tool_output)


def _claude_home_copies() -> list[Callable[[], Path]]:
    return [
        _load(PLUGINS / "abstract/src/abstract/paths.py").get_claude_home,
        _load(PLUGINS / "leyline/src/leyline/plugin_data.py").claude_home,
    ]


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"CLAUDE_HOME": "/srv/home"},
        {"CLAUDE_CONFIG_DIR": "/srv/config"},
        {"CLAUDE_CONFIG_DIR": "/srv/config", "CLAUDE_HOME": "/srv/home"},
        {"CLAUDE_CONFIG_DIR": "", "CLAUDE_HOME": "/srv/home"},
    ],
    ids=["neither", "home", "config-dir", "config-dir-wins", "empty-is-unset"],
)
def test_both_claude_home_helpers_resolve_alike(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("CLAUDE_CONFIG_DIR", "CLAUDE_HOME"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    first, second = _claude_home_copies()
    assert first() == second()
