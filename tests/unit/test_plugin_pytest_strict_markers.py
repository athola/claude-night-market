"""Every plugin suite rejects a marker it has not registered.

Ten plugin configs ran without ``--strict-markers``. None used an
unregistered marker yet, but in those suites a misspelling such as
``@pytest.mark.skip_if`` or ``@pytest.mark.intergration`` is accepted
silently and does nothing, so the test it was meant to gate runs or
hides with no signal. The root config and fourteen plugins already set
the flag; this keeps the rest from drifting back.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import tomllib

PLUGINS = Path(__file__).resolve().parents[2] / "plugins"


def _pytest_configs() -> dict[str, dict]:
    configs = {}
    for pyproject in sorted(PLUGINS.glob("*/pyproject.toml")):
        tool = tomllib.loads(pyproject.read_text()).get("tool", {})
        ini = tool.get("pytest", {}).get("ini_options")
        if ini is not None:
            configs[pyproject.parent.name] = ini
    return configs


def test_most_plugins_configure_pytest() -> None:
    """A scan that finds no configs would pass the check below vacuously."""
    assert len(_pytest_configs()) > 15


@pytest.mark.parametrize("plugin", sorted(_pytest_configs()))
def test_the_suite_runs_with_strict_markers(plugin: str) -> None:
    """
    GIVEN a plugin's pytest configuration
    WHEN its suite collects a misspelled marker
    THEN collection fails, because strict markers are on
    """
    ini = _pytest_configs()[plugin]
    addopts = ini.get("addopts", "")
    flags = addopts.split() if isinstance(addopts, str) else addopts
    assert "--strict-markers" in flags or ini.get("strict_markers") is True, (
        f"plugins/{plugin}/pyproject.toml: add --strict-markers to addopts"
    )
