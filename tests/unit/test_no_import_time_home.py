"""No module may freeze the home directory into a constant at import.

``conjure/scripts/provider_ledger.py`` held
``DEFAULT_LEDGER_PATH = Path.home() / ...``. conjure's autouse fixture
points HOME at a temp directory, but pytest imports every test module
before any fixture runs, so the constant already named the developer's
real home. ``main(["--all"])`` in the setup tests then overwrote the
developer's provider-state cache with the test's probe results.

A home path read inside a function follows HOME, which is what every
suite's isolation fixture relies on. This scans module-level statements
of shipped code for one that reads it at import instead.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

#: Trees that are not this repository's shipped code.
_SKIP = {".venv", ".uv-cache", "__pycache__", "tests", "node_modules", ".git"}

#: Calls that resolve the home directory, as ``ast.unparse`` prints them.
_HOME_READS = (
    "Path.home()",
    "expanduser(",
    "environ['HOME']",
    "environ.get('HOME'",
    "getenv('HOME'",
)


def _shipped_sources() -> list[Path]:
    found = []
    for top in (REPO / "plugins", REPO / "scripts"):
        for directory, subdirs, files in os.walk(top):
            subdirs[:] = [d for d in subdirs if d not in _SKIP]
            found.extend(Path(directory) / f for f in files if f.endswith(".py"))
    return found


def _import_time_home_reads(source: str) -> list[int]:
    """Line numbers of import-time expressions that read the home directory.

    Module and class assignments run at import, and so do the default
    arguments of a function. A function body does not.
    """
    lines = []
    pending: list[ast.AST] = list(ast.parse(source).body)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.ClassDef):
            pending.extend(node.body)
            continue
        parts: list[ast.AST] = []
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            parts = [node]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            parts = [d for d in (*node.args.defaults, *node.args.kw_defaults) if d]
        if any(read in ast.unparse(part) for part in parts for read in _HOME_READS):
            lines.append(node.lineno)
    return sorted(lines)


def test_the_detector_flags_a_frozen_home() -> None:
    """A detector that never fires would pass this file vacuously."""
    sample = 'from pathlib import Path\nSTATE = Path.home() / ".claude"\n'
    assert _import_time_home_reads(sample) == [2]


@pytest.mark.parametrize(
    "source",
    [
        'X = os.environ["HOME"]\n',
        'X = os.environ.get("HOME")\n',
        'X = Path("~/.claude").expanduser()\n',
        "class C:\n    P = Path.home()\n",
        "def f(p=Path.home()):\n    return p\n",
        "class C:\n    def f(self, *, p=Path.home()):\n        return p\n",
    ],
)
def test_the_detector_flags_each_import_time_form(source: str) -> None:
    assert _import_time_home_reads(source)


def test_the_detector_allows_a_home_read_inside_a_function() -> None:
    sample = "from pathlib import Path\ndef state():\n    return Path.home()\n"
    assert _import_time_home_reads(sample) == []


def test_no_shipped_module_reads_home_at_import() -> None:
    """
    GIVEN the plugins' and scripts' shipped Python
    WHEN a module-level assignment resolves the home directory
    THEN the scan reports it, because no HOME fixture can redirect it
    """
    sources = _shipped_sources()
    assert len(sources) > 500, "the scan found almost no shipped code"
    offenders = [
        f"{path.relative_to(REPO)}:{line}"
        for path in sources
        for line in _import_time_home_reads(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, (
        "these freeze the home directory at import; read it inside the "
        "function that uses it:\n  " + "\n  ".join(offenders)
    )
