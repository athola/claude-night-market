"""The root conftest ignores caches by path parts below the root, not substrings."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

_spec = importlib.util.spec_from_file_location(
    "_root_conftest", Path(__file__).resolve().parents[2] / "conftest.py"
)
assert _spec is not None
assert _spec.loader is not None
_root_conftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_root_conftest)


def _ignored(root: Path, path: Path) -> bool | None:
    return _root_conftest.pytest_ignore_collect(path, SimpleNamespace(rootpath=root))


def test_a_checkout_under_a_worktrees_ancestor_is_still_collected() -> None:
    root = Path("/home/u/.worktrees/repo")
    assert _ignored(root, root / "tests" / "test_a.py") is None


def test_a_name_that_merely_contains_venv_is_collected() -> None:
    root = Path("/repo")
    assert _ignored(root, root / "tests" / "my.venvtools" / "test_a.py") is None


def test_a_venv_below_the_root_is_ignored() -> None:
    root = Path("/repo")
    assert _ignored(root, root / "plugins" / "x" / ".venv" / "lib") is True
    assert _ignored(root, root / ".worktrees" / "feature" / "tests") is True
