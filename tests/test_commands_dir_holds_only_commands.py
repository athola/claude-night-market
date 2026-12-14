"""A plugin's ``commands/`` directory holds slash commands and nothing else.

``claude plugin validate --strict`` reads every markdown file under
``commands/``, nested ones included, as a command and warns on each one
without frontmatter. Strict mode turns those warnings into a failure. On
2026-12-02 sanctum failed strict for 28 module files kept under
``commands/``. They now live in ``command-modules/``, which the harness
never scans.
"""

from __future__ import annotations

from pathlib import Path

import pytest

PLUGINS = Path(__file__).resolve().parent.parent / "plugins"


@pytest.mark.unit
def test_no_markdown_is_nested_below_a_commands_directory() -> None:
    """A nested file under commands/ fails strict plugin validation."""
    nested = sorted(
        str(path.relative_to(PLUGINS)) for path in PLUGINS.glob("*/commands/*/**/*.md")
    )
    assert not nested, (
        "Move these out of commands/ (sanctum uses command-modules/): "
        + ", ".join(nested)
    )
