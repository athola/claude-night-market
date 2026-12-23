"""``make clean`` deletes only the plugin's own literal paths."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

PLUGINS = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("plugin", ["abstract", "conserve", "pensive", "sanctum"])
def test_clean_paths_cannot_be_replaced_from_the_command_line(plugin: str) -> None:
    """Given CLEAN_PATHS on the command line, then clean ignores the value."""
    # A dry run started from `make test` would inherit its flags.
    env = {k: v for k, v in os.environ.items() if not k.startswith("MAKE")}
    plan = subprocess.run(
        ["make", "-n", "-C", str(PLUGINS / plugin), "clean", "CLEAN_PATHS=/tmp/zzz"],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    ).stdout

    assert "/tmp/zzz" not in plan
    assert "rm -rf build dist" in plan
