"""The project is night-market-flow, and the old name stays only where it must.

The repository and the marketplace were both called claude-night-market. A
leftover install id fails for a new user, and GitHub's search does not
follow the redirect: a Discussion search under the old name returns 0 hits
instead of an error. The files below keep the old name for a reason.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
OLD = "claude-night-market"
NEW = "night-market-flow"

#: Where the old name is right, and why.
KEPT = {
    "CHANGELOG.md": "history",
    "docs/adr/0007-github-discussions-integration.md": "a dated decision",
    "docs/karpathy-derivation/project-brief.md": "a dated brief",
    "plugins/abstract/docs/adr/0001-2025-12-04-architecture-governance-process.md": (
        "a dated decision"
    ),
    "plugins/attune/skills/skill-library-mission/SKILL.md": "names a past run",
    "plugins/attune/skills/skill-library-mission/references/mission-prompt.md": (
        "names a past run"
    ),
    "plugins/memory-palace/src/memory_palace/paths.py": "cites a measured incident",
    "README.md": "tells an existing user how to move",
    "book/src/introduction.md": "tells an existing user how to move",
    "book/src/getting-started/installation.md": "tells an existing user how to move",
    "book/src/plugins/leyline.md": "tells an existing user how to move",
    "book/src/reference/capabilities-commands-extended.md": "documents the move",
    "book/src/reference/safety-and-network.md": "documents the move",
    "docs/adr/0034-renamed-marketplace-migrates-itself.md": "decides the move",
    "plugins/leyline/README.md": "documents the move",
    "plugins/leyline/commands/migrate-marketplace.md": "moves an install",
    "plugins/leyline/hooks/marketplace_move.py": "moves an install",
    "plugins/leyline/scripts/migrate_marketplace.py": "moves an install",
    "plugins/leyline/tests/test_migrate_marketplace.py": "moves an install",
    "plugins/sanctum/tests/unit/test_update_plugins_modules.py": (
        "covers a migrated install"
    ),
    "plugins/leyline/hooks/auto-star-repo.sh": "keeps the marker users have",
    "plugins/leyline/tests/test_auto_star_repo.py": "keeps the marker users have",
    "book/src/reference/capabilities-hooks.md": "documents that marker",
    "book/theme/js/achievements.js": "keeps a reader's saved progress",
    "tests/unit/test_project_rename.py": "this test",
}


def _files_with(pattern: str) -> set[str]:
    found = subprocess.run(
        ["git", "grep", "-IlE", pattern],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return set(found.stdout.split("\n")) - {""}


def test_the_marketplace_has_the_new_name() -> None:
    manifest = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    assert manifest["name"] == NEW


def test_the_old_name_is_only_where_it_is_kept() -> None:
    stray = sorted(_files_with(OLD) - set(KEPT))
    assert not stray, f"these still say {OLD}: {stray}"


def test_prose_uses_the_full_name() -> None:
    """The short form, "Night Market", is neither the old name nor the new.

    A line break may fall inside the name. The book's reader ranks, such as
    "Night Market Visitor", are not the project's name.
    """
    short = re.compile(
        r"Night Market(?!\s+(?:>\s*)?Flow)(?! (?:Visitor|Regular|Expert|Master)\b)"
    )
    own_text = {"CHANGELOG.md", "tests/unit/test_project_rename.py"}
    stray = []
    for name in sorted(_files_with("Night Market")):
        text = (ROOT / name).read_text(encoding="utf-8")
        text = text.replace("Claude Night Market until", "").replace(
            "was Claude Night Market", ""
        )
        if name not in own_text and short.search(text):
            stray.append(name)
    assert not stray, f"write Night Market Flow in: {stray}"


@pytest.mark.parametrize("page", ["README.md", "book/src/introduction.md"])
def test_an_entry_page_says_that_the_project_was_renamed(page: str) -> None:
    text = (ROOT / page).read_text(encoding="utf-8")
    assert "Renamed in December 2026" in text
    assert "installation.md#moving-from-claude-night-market" in text


def test_every_exception_is_still_needed() -> None:
    unused = sorted(
        set(KEPT) - _files_with(OLD) - {"tests/unit/test_project_rename.py"}
    )
    assert not unused, f"remove these from KEPT: {unused}"


@pytest.mark.parametrize(
    ("pattern", "why"),
    [
        (r"plugin install (athola/|athola@)", "a plugin is not a repository"),
        (r"claude install [a-z./-]+", "this installs a version of Claude Code"),
        (r"claude plugins? add ", "there is no such command"),
        (rf"plugin install [a-z-]+@{OLD}", "a new user gets the new name"),
        (rf"marketplace add athola/{OLD}", "a new user gets the new name"),
    ],
)
def test_no_document_gives_an_install_command_that_fails(
    pattern: str, why: str
) -> None:
    """The exceptions in ``KEPT`` cover a mention, not an instruction."""
    history = {name for name, reason in KEPT.items() if reason == "history"}
    tests = {
        n for n in _files_with(pattern) if "/tests/" in n or n.startswith("tests/")
    }
    wrong = sorted(_files_with(pattern) - history - tests)
    assert not wrong, f"{why}: {wrong}"


def test_every_install_id_in_the_docs_names_a_shipped_plugin() -> None:
    plugins = {p["name"] for p in _marketplace_plugins()}
    pattern = re.compile(rf"plugin install ([\w-]+)@{NEW}")
    for name in _files_with(rf"plugin install [a-z-]+@{NEW}"):
        text = (ROOT / name).read_text(encoding="utf-8")
        unknown = set(pattern.findall(text)) - plugins - {"name"}
        assert not unknown, f"{name} installs {unknown}"


def _marketplace_plugins() -> list[dict]:
    manifest = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    return manifest["plugins"]
