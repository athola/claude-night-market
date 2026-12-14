"""Tests for CON-001..022 refactors.

Each test name describes the behavior verified, not the implementation detail.
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

# ---------------------------------------------------------------------------
# Module loaders (avoid import-side-effects from sys.path mutation)
# ---------------------------------------------------------------------------

_PLUGIN_ROOT = Path(__file__).parent.parent


def _load_module(rel_path: str) -> types.ModuleType:
    """Load a module by path without polluting sys.modules permanently."""
    abs_path = _PLUGIN_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(abs_path.stem, abs_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr] - loader is None only when spec is None, guarded by assert above
    return mod


_ts_mod = _load_module("hooks/tool_output_summarizer.py")

# ecosystems is part of the context_scanner package; add scripts/ to path
_scripts_dir = str(_PLUGIN_ROOT / "scripts")
if _scripts_dir not in sys.path:
    sys.path.insert(0, _scripts_dir)
import context_scanner.ecosystems as _eco_mod  # noqa: E402 - must come after sys.path.insert above

scan_directory = _eco_mod.scan_directory

# ---------------------------------------------------------------------------
# CON-002: _get_ccr_int_setting helper extracted from duplicated CCR getters
# ---------------------------------------------------------------------------


def test_ts_has_get_ccr_int_setting_helper():
    ts = _ts_mod
    assert hasattr(ts, "_get_ccr_int_setting"), (
        "_get_ccr_int_setting must be a module-level helper"
    )


def test_get_ccr_int_setting_returns_default_when_unset(monkeypatch):
    monkeypatch.delenv("CONSERVE_CCR_THRESHOLD", raising=False)
    result = _ts_mod._get_ccr_int_setting(
        "CONSERVE_CCR_THRESHOLD", 999, "CONSERVE_CCR_THRESHOLD"
    )
    assert result == 999


def test_get_ccr_int_setting_parses_valid_int(monkeypatch):
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", "12345")
    result = _ts_mod._get_ccr_int_setting(
        "CONSERVE_CCR_THRESHOLD", 999, "CONSERVE_CCR_THRESHOLD"
    )
    assert result == 12345


def test_get_ccr_int_setting_returns_default_on_invalid(monkeypatch):
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", "not-a-number")
    result = _ts_mod._get_ccr_int_setting(
        "CONSERVE_CCR_THRESHOLD", 999, "CONSERVE_CCR_THRESHOLD"
    )
    assert result == 999


# ---------------------------------------------------------------------------
# CON-001: scan_directory walks through _walk_limited (depth cap, exclusions)
# ---------------------------------------------------------------------------


def test_scan_directory_skips_excluded_dirs_and_files_past_depth_limit(tmp_path):
    (tmp_path / "main.py").write_text("print('hello')")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "dep.js").write_text("")
    at_limit = tmp_path.joinpath(*"abcdefgh")
    at_limit.mkdir(parents=True)
    (at_limit / "kept.py").write_text("")
    past_limit = at_limit / "i"
    past_limit.mkdir()
    (past_limit / "dropped.py").write_text("")

    result = scan_directory(tmp_path)

    assert result.total_files == 2


# ---------------------------------------------------------------------------
# CON-003 / models exclusions: ScanResult.exclusions populated
# ---------------------------------------------------------------------------


def test_scan_directory_names_the_top_level_dirs_it_excluded(tmp_path):
    (tmp_path / "main.py").write_text("print('hello')")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "pkg.egg-info").mkdir()
    (tmp_path / "src").mkdir()
    result = scan_directory(tmp_path)
    assert sorted(result.exclusions) == ["node_modules", "pkg.egg-info"]


def test_scan_directory_reports_no_exclusions_for_a_plain_tree(tmp_path):
    (tmp_path / "main.py").write_text("print('hello')")
    result = scan_directory(tmp_path)
    assert result.exclusions == []
