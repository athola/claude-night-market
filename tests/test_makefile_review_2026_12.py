"""Plugin Makefile targets do what their help says (Makefile review, Dec 2026).

Each test runs the real target, a dry run where only the command line
matters, or a scratch copy of the plugin where the defect needs a broken
tree. Finding ids (MK-A*, MK-B*, MK-C*) are from the 2026-12-19 review.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"


def _env(**extra: str) -> dict[str, str]:
    environ = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("MAKE", "GIT_")) and k != "VIRTUAL_ENV"
    }
    environ["PATH"] = os.pathsep.join(
        p
        for p in environ["PATH"].split(os.pathsep)
        if not p.startswith(str(ROOT / ".venv"))
    )
    environ.update(extra)
    return environ


def _make(directory: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["make", "--no-print-directory", "-C", str(directory), *args],
        env=_env(**env),
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


def _plan(plugin: str, *args: str, **env: str) -> str:
    result = _make(PLUGINS / plugin, "-n", *args, **env)
    assert result.returncode == 0, result.stderr
    return result.stdout


def _shim(tmp_path: Path, name: str, body: str) -> Path:
    shims = tmp_path / "shims"
    shims.mkdir(exist_ok=True)
    tool = shims / name
    tool.write_text(f"#!/bin/sh\n{body}\n")
    tool.chmod(0o755)
    return shims


def _scratch(tmp_path: Path, plugin: str) -> Path:
    """Copy one plugin, and the shared make config it includes, to tmp."""
    shutil.copytree(
        PLUGINS / "abstract" / "config",
        tmp_path / "plugins" / "abstract" / "config",
    )
    shutil.copytree(
        PLUGINS / plugin,
        tmp_path / "plugins" / plugin,
        ignore=shutil.ignore_patterns(".venv", "__pycache__", ".*_cache"),
    )
    return tmp_path / "plugins" / plugin


# --- shared make config and abstract ---------------------------------


def test_clean_ignores_clean_extra_from_the_environment() -> None:
    """MK-A6: `CLEAN_EXTRA ?=` let an exported value reach `rm -rf`."""
    plan = _plan("conserve", "clean", CLEAN_EXTRA="../../escape")
    assert "../../escape" not in plan
    plan = _plan("conserve", "clean", "CLEAN_EXTRA=../../escape")
    assert "../../escape" not in plan


def test_a_plugin_set_clean_extra_still_reaches_clean() -> None:
    """The guard keeps what a plugin's own Makefile adds."""
    assert "security-report.json" in _plan("sanctum", "clean")


def test_base_mk_carries_no_dead_helper() -> None:
    """MK-A7: file_exists was defined and never called."""
    base = (PLUGINS / "abstract/config/make/base.mk").read_text()
    assert "file_exists" not in base


@pytest.mark.parametrize("target", ["check-changelog", "update-changelog"])
def test_abstract_drops_changelog_targets_that_did_nothing(target: str) -> None:
    """MK-A4: both printed a pointer to a skill and exited 0."""
    result = _make(PLUGINS / "abstract", target)
    assert result.returncode != 0
    assert "Unknown target" in result.stdout


def test_abstract_check_scans_without_the_report_stub() -> None:
    """MK-A1: --report short-circuited --scan, so check could not fail."""
    plan = _plan("abstract", "check")
    assert "abstract_validator.py --scan" in plan
    assert "--report" not in plan


# --- memory-profile and benchmark -------------------------------------

PLUGIN_MAKEFILES = sorted(PLUGINS.glob("*/Makefile"))


@pytest.mark.parametrize("makefile", PLUGIN_MAKEFILES, ids=lambda p: p.parent.name)
def test_no_plugin_defines_memory_profile(makefile: Path) -> None:
    """MK-B10, MK-C2, MK-C3: no function carries @profile, so the target
    printed nothing, and leyline's loop ran update_all_plugins.py and
    tome's ran a network canary. memory_profiler is no dependency either.
    """
    assert not re.search(r"^memory-profile:", makefile.read_text(), re.M)


@pytest.mark.parametrize("makefile", PLUGIN_MAKEFILES, ids=lambda p: p.parent.name)
def test_benchmark_is_not_copied_into_plugin_makefiles(makefile: Path) -> None:
    """MK-A8, MK-C10: eight byte-identical copies, now one in python.mk."""
    assert not re.search(r"^benchmark:", makefile.read_text(), re.M)


def test_benchmark_comes_from_python_mk() -> None:
    """The shared recipe still reaches every python.mk plugin."""
    assert "pytest_benchmark" in _plan("tome", "benchmark")
