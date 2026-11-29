"""Hook text that sends the model to a skill or command names one that exists.

The #1055 renames moved 32 skills and two commands. A hook string naming
the old id points the model at nothing, and no plugin test reads those
strings.
"""

from __future__ import annotations

import re
from pathlib import Path

PLUGINS = Path(__file__).resolve().parents[2] / "plugins"
_SKILL = re.compile(r"Skill\(([a-z][a-z0-9-]*):([a-z][a-z0-9-]*)\)")
_COMMAND = re.compile(r"(?<![\w/.])/([a-z][a-z0-9-]*):([a-z][a-z0-9-]*)\b")


def _hook_sources() -> list[Path]:
    return sorted(PLUGINS.glob("*/hooks/*.py"))


def _skill_exists(plugin: str, name: str) -> bool:
    return (PLUGINS / plugin / "skills" / name / "SKILL.md").is_file()


def _slash_target_exists(plugin: str, name: str) -> bool:
    """A slash name runs a command or a user-invocable skill."""
    command = PLUGINS / plugin / "commands" / f"{name}.md"
    return command.is_file() or _skill_exists(plugin, name)


def test_every_skill_a_hook_names_exists() -> None:
    """GIVEN every plugin hook's source
    WHEN each Skill(plugin:name) it contains is looked up
    THEN a SKILL.md exists for it
    """
    missing = [
        f"{path.relative_to(PLUGINS)}: Skill({plugin}:{name})"
        for path in _hook_sources()
        for plugin, name in _SKILL.findall(path.read_text(encoding="utf-8"))
        if (PLUGINS / plugin).is_dir() and not _skill_exists(plugin, name)
    ]
    assert missing == []


def test_every_command_a_hook_names_exists() -> None:
    """GIVEN every plugin hook's source
    WHEN each /plugin:name it contains is looked up
    THEN a command or skill exists for it
    """
    missing = [
        f"{path.relative_to(PLUGINS)}: /{plugin}:{name}"
        for path in _hook_sources()
        for plugin, name in _COMMAND.findall(path.read_text(encoding="utf-8"))
        if (PLUGINS / plugin).is_dir() and not _slash_target_exists(plugin, name)
    ]
    assert missing == []
