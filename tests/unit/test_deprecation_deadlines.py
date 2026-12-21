"""A deprecation that names its removal release must be gone by that release.

tome ``group_by_theme`` and four phantom names warned "will be removed in
1.11.0", and 1.11.0 shipped with all of them still present. Their tests
pinned the wording of the warning, so they stayed green: a test that
checks the promise is stated cannot see the promise come due.

This compares each stated removal release against the version of the
plugin that makes the promise, so the release that should remove a name
is the one that fails while the name is still there.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
import tomllib

REPO = Path(__file__).resolve().parents[2]
PLUGINS = REPO / "plugins"

#: "will be removed in 1.11.0", the phrasing every dated deprecation uses.
_PROMISE = re.compile(r"will be\s+removed in (\d+)\.(\d+)\.(\d+)")

#: Trees that hold other people's code, or tests that quote a promise.
_SKIP_PARTS = {".venv", ".uv-cache", "__pycache__", "tests", "node_modules"}


def _version(plugin: Path) -> tuple[int, ...]:
    project = tomllib.loads((plugin / "pyproject.toml").read_text())["project"]
    return tuple(int(part) for part in project["version"].split(".")[:3])


def _sources(plugin: Path) -> list[Path]:
    """Every ``.py`` file of a plugin, pruning skipped trees before descent."""
    found = []
    for directory, subdirs, files in os.walk(plugin):
        subdirs[:] = [d for d in subdirs if d not in _SKIP_PARTS]
        found.extend(Path(directory) / f for f in files if f.endswith(".py"))
    return found


def _promises() -> list[tuple[str, tuple[int, ...], tuple[int, ...]]]:
    """Return ``(location, removal release, plugin version)`` per promise.

    A warning message is often split across two string literals, so the
    newline and indentation between them are folded before matching.
    """
    found = []
    for plugin in sorted(
        p for p in PLUGINS.iterdir() if (p / "pyproject.toml").is_file()
    ):
        version = _version(plugin)
        for source in _sources(plugin):
            text = re.sub(r'"\s*\n\s*(?:f?")', "", source.read_text(encoding="utf-8"))
            for match in _PROMISE.finditer(text):
                removal = tuple(int(group) for group in match.groups())
                found.append((str(source.relative_to(REPO)), removal, version))
    return found


def test_the_scan_reads_plugin_versions() -> None:
    """A scan that cannot read a version would skip every promise."""
    assert _version(PLUGINS / "tome") >= (1, 0, 0)


def test_the_pattern_matches_a_split_warning() -> None:
    """The folding step is what lets a two-literal message be found."""
    text = re.sub(
        r'"\s*\n\s*(?:f?")',
        "",
        'warn(\n    "x has no caller and will be "\n    "removed in 2.0.0",\n)',
    )
    assert _PROMISE.search(text)


@pytest.mark.parametrize(
    ("location", "removal", "version"),
    _promises(),
    ids=lambda value: value if isinstance(value, str) else None,
)
def test_no_deprecation_outlives_its_removal_release(
    location: str, removal: tuple[int, ...], version: tuple[int, ...]
) -> None:
    """
    GIVEN a deprecation warning that names the release removing it
    WHEN the plugin's version has reached that release
    THEN the deprecated name is gone, rather than still warning
    """
    assert version < removal, (
        f"{location} promises removal in {'.'.join(map(str, removal))}, "
        f"and the plugin is at {'.'.join(map(str, version))}. Remove the "
        "name, or move the release it names and say why in the CHANGELOG."
    )
