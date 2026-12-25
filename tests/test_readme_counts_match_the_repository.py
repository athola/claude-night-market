"""The README's badges are claims, and claims drift.

The skills badge read 209 while 211 shipped, and the "What's New"
section said four plugins carry a `workflows/` script on a branch where
all 23 do. Both were true when written. Neither had anything watching
it, which is the same defect this repository has been closing all
cycle: a documented number with no gate is a number that is right once.

Exemplar practice for plugin-collection READMEs is to generate the
index section from the manifest. That is the better fix and a larger
one. This gate is the cheaper half: it does not write the numbers, it
refuses to let them be wrong.

Scope is deliberately narrow. Only counts that are mechanically
derivable from the tree are checked, because a gate that needs
judgment to satisfy gets edited to pass rather than obeyed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
README = REPO_ROOT / "README.md"


def _readme() -> str:
    return README.read_text(encoding="utf-8")


def _actual_plugins() -> int:
    return len(list((REPO_ROOT / "plugins").glob("*/.claude-plugin/plugin.json")))


def _actual_skills() -> int:
    return len(list((REPO_ROOT / "plugins").glob("*/skills/*/SKILL.md")))


def _badge_value(label: str) -> int:
    """Return the number in a shields.io badge, e.g. `plugins-23-orange`."""
    match = re.search(rf"badge/{label}-(\d+)-", _readme())
    assert match is not None, f"README has no {label} badge to check"
    return int(match.group(1))


def _actual_version() -> str:
    """Return the version every shipped plugin agrees on.

    The ecosystem releases in lockstep, so a split here means a bump
    stopped halfway and the README cannot be checked against it.
    """
    manifests = sorted((REPO_ROOT / "plugins").glob("*/.claude-plugin/plugin.json"))
    versions = {
        json.loads(manifest.read_text(encoding="utf-8"))["version"]
        for manifest in manifests
    }

    assert len(versions) == 1, f"plugins disagree on the version: {sorted(versions)}"
    return versions.pop()


def test_version_badge_matches_the_shipped_plugin_manifests() -> None:
    """GIVEN the version every plugin manifest declares.

    WHEN a reader trusts the README badge
    THEN the badge names the version that ships

    This is the second one that drifted: the badge read 1.9.20 through
    the whole 1.9.21 bump, because the bump script rewrites manifests
    and the badge is prose.
    """
    match = re.search(r"badge/version-([0-9][^-]*)-", _readme())

    assert match is not None, "README has no version badge to check"
    assert match.group(1) == _actual_version()


def test_the_openclaw_bridge_has_the_shipped_version() -> None:
    """It said 1.7.1 and 142 skills while 2.0.0 shipped 202."""
    bridge = REPO_ROOT / "bridge" / "openclaw" / "openclaw.plugin.json"
    manifest = json.loads(bridge.read_text(encoding="utf-8"))
    assert manifest["version"] == _actual_version()
    assert not re.search(r"\d+ curated skills", manifest["description"])


def test_plugin_badge_matches_the_plugin_directories() -> None:
    """GIVEN the plugins the repository ships.

    WHEN a reader trusts the README badge
    THEN the badge names the number that ships
    """
    assert _badge_value("plugins") == _actual_plugins()


def test_skill_badge_matches_the_shipped_skill_files() -> None:
    """GIVEN every SKILL.md under a plugin.

    WHEN a reader trusts the README badge
    THEN the badge names the number that ships

    This is the one that drifted: 209 against 211 on disk.
    """
    assert _badge_value("skills") == _actual_skills()


def test_the_plugin_count_in_prose_matches_the_badge() -> None:
    """GIVEN the "What's Inside" section stating a plugin count.

    WHEN it disagrees with the badge above it
    THEN one of the two is wrong and the reader cannot tell which
    """
    prose = re.search(r"(\d+) plugins in four layers", _readme())

    assert prose is not None, "README no longer states a plugin count in prose"
    assert int(prose.group(1)) == _actual_plugins()


def test_the_plugin_table_has_one_row_for_every_plugin() -> None:
    """GIVEN the "What's Inside" table

    WHEN a plugin is added, renamed or removed
    THEN the table must follow, and each row must link to its book page
    """
    rows = re.findall(
        r"^\| [^|]* \| \[`([a-z-]+)`\]\((book/src/plugins/[a-z-]+\.md)\) \|",
        _readme(),
        re.MULTILINE,
    )
    shipped = [
        path.parents[1].name
        for path in (REPO_ROOT / "plugins").glob("*/.claude-plugin/plugin.json")
    ]

    assert sorted(name for name, _ in rows) == sorted(shipped)
    for name, page in rows:
        assert page == f"book/src/plugins/{name}.md"
        assert (REPO_ROOT / page).is_file(), f"{page} is missing"


@pytest.mark.parametrize("layer", ["Foundation", "Utility", "Domain", "Meta"])
def test_every_layer_has_a_group_in_the_table(layer: str) -> None:
    assert f"| **{layer}** | [`" in _readme()
