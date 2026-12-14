"""The renderers package keeps every name its importers ask for.

``context_scanner/renderers.py`` became a package of submodules. The
package ``__init__`` re-exports what callers imported from the old
module, so no caller changed. This test finds those imports itself
rather than listing them, so a new caller is covered without an edit.
"""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPTS = PLUGIN / "scripts"
RENDERERS = SCRIPTS / "context_scanner" / "renderers"


def _names_imported_from_renderers() -> dict[str, list[str]]:
    """Map each imported name to the files importing it from renderers."""
    found: dict[str, list[str]] = {}
    for root in (SCRIPTS, PLUGIN / "tests"):
        for path in root.rglob("*.py"):
            if RENDERERS in path.parents:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom) or node.module is None:
                    continue
                if node.module.split(".")[-1] != "renderers":
                    continue
                for alias in node.names:
                    rel = str(path.relative_to(PLUGIN))
                    found.setdefault(alias.name, []).append(rel)
    return found


@pytest.mark.unit
def test_every_imported_name_resolves_on_the_package() -> None:
    """Every name imported from renderers exists on the package.

    GIVEN every `from ... renderers import X` in conserve's scripts and tests
    WHEN context_scanner.renderers is imported as a package
    THEN each X is an attribute of it.
    """
    imported = _names_imported_from_renderers()
    assert imported, "no importer found: the scan is not looking where callers are"

    sys.path.insert(0, str(SCRIPTS))
    try:
        package = importlib.import_module("context_scanner.renderers")
    finally:
        sys.path.remove(str(SCRIPTS))

    missing = {n: files for n, files in imported.items() if not hasattr(package, n)}
    assert not missing, f"names the package no longer provides: {missing}"
