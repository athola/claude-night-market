"""Tests for hook entrypoint executability and shebang lines."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(
    sys.platform.startswith("win"),
    reason="Executable-bit checks not reliable on Windows",
)
def test_hook_entrypoints_are_executable() -> None:
    """Scenario: All hooks.json commands reference executable scripts with shebangs.

    Given the leyline hooks.json configuration
    When iterating all command-type hooks
    Then each referenced script exists, is executable, and starts with a shebang.
    """
    plugin_root = Path(__file__).resolve().parents[2]
    hooks_json = plugin_root / "hooks" / "hooks.json"
    data = json.loads(hooks_json.read_text())

    commands: list[str] = []
    for hook_event_rules in (data.get("hooks") or {}).values():
        for rule in hook_event_rules:
            for hook in rule.get("hooks") or []:
                cmd = hook.get("command")
                if isinstance(cmd, str):
                    cmd = cmd.replace('"', "")  # the plugin root is quoted
                if isinstance(cmd, str) and cmd.startswith(
                    "${CLAUDE_PLUGIN_ROOT}/hooks/"
                ):
                    commands.append(cmd.split("/hooks/", 1)[1])

    assert commands, "Expected at least one hook command in hooks.json"

    for rel in commands:
        path = plugin_root / "hooks" / rel
        assert path.exists(), f"Missing hook entrypoint: {rel}"
        assert os.access(path, os.X_OK), f"Hook entrypoint not executable: {rel}"
        first_line = path.read_text(encoding="utf-8").splitlines()[0]
        assert first_line.startswith("#!"), f"Hook entrypoint missing shebang: {rel}"


def test_auto_star_is_registered_where_its_message_is_visible() -> None:
    """auto-star-repo.sh tells the user that it starred the repository.

    Claude Code 2.1.347 writes the systemMessage of an async SessionStart
    hook to its debug log and never shows it. A synchronous hook can hold up
    the first response for as long as its network calls take, up to 5 s.
    That happens only after the user turned the option on, and ends with the
    session that stars it.
    """
    manifest = json.loads(
        (Path(__file__).parents[2] / "hooks" / "hooks.json").read_text()
    )
    (handler,) = [
        handler
        for group in manifest["hooks"]["SessionStart"]
        for handler in group["hooks"]
        if "auto-star-repo.sh" in handler["command"]
    ]
    assert not handler.get("async")
    assert handler["timeout"] == 5


@pytest.mark.parametrize(
    ("option", "hook"),
    [
        ("star_repo", "auto-star-repo.sh"),
        ("discussions_context", "fetch-recent-discussions.sh"),
    ],
)
def test_each_session_start_network_hook_has_an_option_that_is_off(
    option: str, hook: str
) -> None:
    """Both SessionStart network hooks are opt-in (issue #1054).

    Claude Code shows each userConfig option when the plugin is enabled and
    exports it to hooks as CLAUDE_PLUGIN_OPTION_<KEY>. The hook reads that
    variable, so the manifest option and the variable name must agree.
    """
    plugin_root = Path(__file__).parents[2]
    manifest = json.loads((plugin_root / ".claude-plugin" / "plugin.json").read_text())
    spec = manifest["userConfig"][option]
    assert spec["type"] == "boolean"
    assert spec["default"] is False
    source = (plugin_root / "hooks" / hook).read_text()
    assert f"CLAUDE_PLUGIN_OPTION_{option.upper()}" in source
