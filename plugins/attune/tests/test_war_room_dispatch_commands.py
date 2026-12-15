"""The war-room docs reach conjure's entry point in a checkout and an install.

A checkout keeps plugins side by side in ``plugins/<name>/``. An install
keeps them in ``cache/<market>/<name>/<version>/``, so a fixed
``../conjure`` from attune's root finds nothing there. These tests run the
``CONJURE=`` line from ``commands/war-room.md`` under both layouts, and
check that every subcommand the docs name exists in conjure.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ATTUNE = Path(__file__).resolve().parents[1]
CONJURE = ATTUNE.parent / "conjure"
COMMAND = ATTUNE / "commands" / "war-room.md"
DOCS = (
    COMMAND,
    ATTUNE / "skills" / "war-room-playbook" / "SKILL.md",
    ATTUNE / "skills" / "war-room-playbook" / "modules" / "deliberation-protocol.md",
    ATTUNE / "skills" / "war-room-playbook" / "modules" / "configuration.md",
)


def _resolver_line() -> str:
    lines = [
        line for line in COMMAND.read_text().splitlines() if line.startswith("CONJURE=")
    ]
    assert len(lines) == 1, lines
    return lines[0]


def _resolve(plugin_root: Path) -> str:
    result = subprocess.run(
        ["bash", "-c", _resolver_line() + '\nprintf %s "$CONJURE"'],
        env={"CLAUDE_PLUGIN_ROOT": str(plugin_root), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def test_checkout_layout_finds_the_sibling(tmp_path: Path) -> None:
    """Given plugins/<name>/, CONJURE is plugins/conjure."""
    (tmp_path / "plugins" / "attune").mkdir(parents=True)
    (tmp_path / "plugins" / "conjure").mkdir()
    found = Path(_resolve(tmp_path / "plugins" / "attune"))
    assert found.resolve() == (tmp_path / "plugins" / "conjure").resolve()


def test_install_layout_finds_the_newest_version(tmp_path: Path) -> None:
    """Given cache/<market>/<name>/<version>/, CONJURE is the newest."""
    market = tmp_path / "cache" / "claude-night-market"
    (market / "attune" / "1.11.0").mkdir(parents=True)
    for version in ("1.9.2", "1.10.6", "1.11.0"):
        (market / "conjure" / version).mkdir(parents=True)
    found = Path(_resolve(market / "attune" / "1.11.0"))
    assert found.resolve() == (market / "conjure" / "1.11.0").resolve()


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_every_named_subcommand_exists(doc: Path) -> None:
    """Each doc names a subcommand, and conjure provides each one."""
    help_text = subprocess.run(
        ["python3", "-m", "scripts.war_room", "--help"],
        cwd=CONJURE,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    available = set(re.search(r"\{([a-z,]+)\}", help_text).group(1).split(","))
    named = set(re.findall(r"scripts\.war_room (\w+)", doc.read_text()))
    named |= set(re.findall(r"`(panel|consult|tally|suggest) --", doc.read_text()))
    assert named, f"{doc.name} names no war_room subcommand"
    assert named <= available, named - available
