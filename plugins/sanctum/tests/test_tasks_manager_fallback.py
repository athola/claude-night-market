"""tasks_manager.py when the abstract plugin cannot be imported.

The script is installed beside sibling plugins that may be absent. Without
abstract it must still import, warn on stderr, and report tasks as
unavailable rather than crash the PR workflow that imports it.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT_PATH = Path(__file__).parent.parent / "scripts" / "tasks_manager.py"


class _AbstractUninstalled:
    """Meta path finder that reports the abstract package as missing."""

    @staticmethod
    def find_spec(fullname: str, *_args: object) -> None:
        if fullname == "abstract":
            raise ModuleNotFoundError(f"No module named {fullname!r}", name=fullname)


def _hide_abstract(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the abstract package look uninstalled for one test.

    The import then fails with ModuleNotFoundError naming ``abstract``,
    the one failure the script treats as absence. Cached abstract modules
    are dropped so the import cannot short-circuit past the finder.
    """
    for name in [
        m for m in sys.modules if m == "abstract" or m.startswith("abstract.")
    ]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr(sys, "meta_path", [_AbstractUninstalled(), *sys.meta_path])


@pytest.fixture
def stub_module(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Load tasks_manager.py with abstract.tasks_manager_base unimportable."""
    _hide_abstract(monkeypatch)
    spec = importlib.util.spec_from_file_location(
        "sanctum_tasks_manager_stub", SCRIPT_PATH
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "sanctum_tasks_manager_stub", module)
    spec.loader.exec_module(module)
    return module


@pytest.mark.unit
def test_missing_abstract_plugin_warns_on_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN abstract cannot be imported
    WHEN the script loads
    THEN a warning naming the missing plugin goes to stderr.
    """
    _hide_abstract(monkeypatch)
    spec = importlib.util.spec_from_file_location("sanctum_tm_warn", SCRIPT_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "sanctum_tm_warn", module)

    spec.loader.exec_module(module)

    assert "abstract plugin not found" in capsys.readouterr().err


@pytest.mark.unit
def test_stub_reports_tasks_unavailable(stub_module: ModuleType) -> None:
    """GIVEN the stub fallback
    WHEN availability is checked
    THEN tasks are reported unavailable.
    """
    assert stub_module.is_tasks_available() is False


@pytest.mark.unit
def test_stub_reports_unknown_claude_code_version(stub_module: ModuleType) -> None:
    """GIVEN the stub fallback
    WHEN the Claude Code version is read
    THEN it is the string "unknown".
    """
    assert stub_module.get_claude_code_version() == "unknown"


@pytest.mark.unit
def test_stub_detect_ambiguity_finds_nothing(stub_module: ModuleType) -> None:
    """GIVEN the stub fallback
    WHEN ambiguity is detected in any task text
    THEN None comes back.
    """
    assert stub_module.detect_ambiguity("fix all review comments everywhere") is None


@pytest.mark.unit
def test_stub_tasks_manager_refuses_construction(stub_module: ModuleType) -> None:
    """GIVEN the stub fallback
    WHEN a TasksManager is built
    THEN a RuntimeError says the abstract plugin is required.
    """
    with pytest.raises(RuntimeError, match="requires the abstract plugin"):
        stub_module.TasksManager(stub_module.SANCTUM_CONFIG)


@pytest.mark.unit
def test_stub_config_keeps_sanctum_constants_usable(stub_module: ModuleType) -> None:
    """GIVEN the stub fallback
    WHEN plugin constants are read
    THEN they are unchanged and SANCTUM_CONFIG still builds.
    """
    assert stub_module.PLUGIN_NAME == "sanctum"
    assert stub_module.SANCTUM_CONFIG is not None
    assert "fix all review comments" in stub_module.CROSS_CUTTING_KEYWORDS
