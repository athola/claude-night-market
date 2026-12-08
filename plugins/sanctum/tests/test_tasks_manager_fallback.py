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


@pytest.fixture
def stub_module(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Load tasks_manager.py with abstract.tasks_manager_base unimportable."""
    # None in sys.modules makes `from abstract.tasks_manager_base import ...`
    # raise ImportError without touching the real package.
    monkeypatch.setitem(sys.modules, "abstract.tasks_manager_base", None)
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
    monkeypatch.setitem(sys.modules, "abstract.tasks_manager_base", None)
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
