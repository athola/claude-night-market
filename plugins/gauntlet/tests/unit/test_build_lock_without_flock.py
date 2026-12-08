"""The writer lock degrades to "never busy" where ``fcntl`` is missing.

Windows has no advisory locks, so ``build_lock`` must still import, let a
build run, and report no writer as busy. The module decides this at import
time, so each test loads a fresh copy of the source file with ``fcntl``
blocked. The imported ``gauntlet.build_lock`` stays untouched.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

from gauntlet import build_lock as real_lock


def _load_copy(monkeypatch: pytest.MonkeyPatch, *, block_fcntl: bool) -> ModuleType:
    """Load an independent copy of build_lock, optionally without fcntl."""
    if block_fcntl:
        # A None entry makes ``import fcntl`` raise ImportError.
        monkeypatch.setitem(sys.modules, "fcntl", None)
    spec = importlib.util.spec_from_file_location(
        "gauntlet_build_lock_copy", real_lock.__file__
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.unit
class TestImportWithoutFcntl:
    """The import-time probe sets the capability flag."""

    def test_missing_fcntl_marks_flock_unavailable(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """GIVEN fcntl cannot be imported
        WHEN build_lock loads
        THEN it records that flock is unavailable
        """
        lock = _load_copy(monkeypatch, block_fcntl=True)

        assert lock._HAS_FLOCK is False

    def test_available_fcntl_marks_flock_available(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """GIVEN fcntl imports
        WHEN build_lock loads
        THEN it records that flock is available
        """
        pytest.importorskip("fcntl")

        lock = _load_copy(monkeypatch, block_fcntl=False)

        assert lock._HAS_FLOCK is True


@pytest.mark.unit
class TestBehaviorWithoutFlock:
    """Without flock every writer is admitted and none is ever busy."""

    def test_writer_lock_admits_a_second_writer(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """GIVEN no flock
        WHEN two writers open the lock together
        THEN both are told they hold it
        """
        lock = _load_copy(monkeypatch, block_fcntl=True)

        with lock.writer_lock(tmp_path) as first:
            with lock.writer_lock(tmp_path) as second:
                assert (first, second) == (True, True)

    def test_writer_lock_still_creates_the_lock_file(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """GIVEN no flock
        WHEN a writer enters the lock
        THEN the lock file exists for other tools that look for it
        """
        lock = _load_copy(monkeypatch, block_fcntl=True)

        with lock.writer_lock(tmp_path):
            assert (tmp_path / lock.LOCK_NAME).exists()

    def test_writer_busy_ignores_a_lock_held_by_a_real_writer(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """GIVEN no flock and a real writer holding the kernel lock
        WHEN the probe asks whether a writer is busy
        THEN it answers False because it cannot see the lock
        """
        pytest.importorskip("fcntl")
        lock = _load_copy(monkeypatch, block_fcntl=True)

        with real_lock.writer_lock(tmp_path) as held:
            assert held is True
            assert real_lock.writer_busy(tmp_path) is True
            assert lock.writer_busy(tmp_path) is False

    def test_writer_busy_is_false_when_no_lock_file_exists(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """GIVEN no flock and no lock file
        WHEN the probe runs
        THEN it reports not busy
        """
        lock = _load_copy(monkeypatch, block_fcntl=True)

        assert lock.writer_busy(tmp_path) is False
