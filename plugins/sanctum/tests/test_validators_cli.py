"""The structure validators run as a command, on this plugin and on others."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sanctum.validators.__main__ import main

PLUGIN_ROOT = Path(__file__).resolve().parents[1]


def test_this_plugin_has_no_structure_errors(capsys) -> None:
    """
    GIVEN the sanctum plugin as checked out
    WHEN the validators run over it
    THEN no file has an error, so every reference and frontmatter block loads
    """
    assert main([str(PLUGIN_ROOT)]) == 0, capsys.readouterr().out


def test_a_broken_plugin_exits_1_and_names_the_file(tmp_path: Path, capsys) -> None:
    """
    GIVEN a plugin.json naming a missing command and a skill with no name
    WHEN the validators run
    THEN the exit is 1 and each error line names the file it came from
    """
    (tmp_path / ".claude-plugin").mkdir()
    (tmp_path / ".claude-plugin" / "plugin.json").write_text(
        json.dumps(
            {
                "name": "demo",
                "version": "1.0.0",
                "description": "demo",
                "commands": ["./commands/gone.md"],
            }
        )
    )
    skill = tmp_path / "skills" / "nameless"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\ndescription: x\n---\n# Nameless\n")

    assert main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "error: .claude-plugin/plugin.json: Referenced command file not found" in out
    assert "error: skills/nameless/SKILL.md: Missing 'name' field" in out


@pytest.mark.parametrize(
    "component", ["agents/bad.md", "commands/bad.md", "skills/bad/SKILL.md"]
)
def test_a_file_that_is_not_utf8_is_one_error(
    tmp_path: Path, capsys, component: str
) -> None:
    """
    GIVEN a plugin with one component that is not UTF-8 and one nameless skill
    WHEN the validators run
    THEN the unreadable file is named and the other finding is still printed
    """
    (tmp_path / ".claude-plugin").mkdir()
    (tmp_path / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "demo", "version": "1.0.0", "description": "demo"})
    )
    bad = tmp_path / component
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"# Bad \xff\n")
    skill = tmp_path / "skills" / "nameless"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\ndescription: x\n---\n# Nameless\n")

    assert main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert f"error: {component}: Not UTF-8: " in out
    assert "error: skills/nameless/SKILL.md: Missing 'name' field" in out
