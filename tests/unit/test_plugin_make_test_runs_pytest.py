"""``make test`` in a plugin that has tests must run them.

archetypes' Makefile answered ``make test`` with "No test needed
(markdown-only plugin)" while its tests/ held 31 passing tests that
guard paradigm SKILL.md content. ``make test`` from the repo root still
ran them, but only by accident: the runner greps for ``^test:``, the
no-op was declared as ``lint format test:``, and so the runner fell
through to its pyproject branch. Anyone running the plugin's own target
was told there was nothing to run.

``make -n`` prints the recipe without running it, so this reads what
each target would do rather than trusting its comment.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

PLUGINS = Path(__file__).resolve().parents[2] / "plugins"


def _plugins_with_tests() -> list[str]:
    return sorted(
        plugin.name
        for plugin in PLUGINS.iterdir()
        if (plugin / "Makefile").is_file()
        and any(
            ".venv" not in path.parts for path in (plugin / "tests").rglob("test_*.py")
        )
    )


def test_most_plugins_have_tests() -> None:
    """A scan that finds no suites would pass the check below vacuously."""
    assert len(_plugins_with_tests()) > 15


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
@pytest.mark.parametrize("plugin", _plugins_with_tests())
def test_make_test_invokes_pytest(plugin: str) -> None:
    """
    GIVEN a plugin with test files and a Makefile
    WHEN its test target is dry-run
    THEN the recipe it would execute runs pytest
    """
    result = subprocess.run(
        ["make", "-s", "-n", "-C", str(PLUGINS / plugin), "test"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert "pytest" in result.stdout, (
        f"plugins/{plugin}: `make test` would not run pytest; it prints:\n"
        f"{result.stdout[:400]}{result.stderr[:400]}"
    )
