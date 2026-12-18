"""Tests for the deferred-item ledger lock.

Path resolution is covered by tests/test_ledger_utils.py.
"""

from __future__ import annotations

import json
from pathlib import Path

import _vendored_leyline_atomic_file
import pytest
from deferred_item_watcher import write_ledger_entry


class TestLedgerLockWithoutFlock:
    """On a platform without fcntl or msvcrt the lock is a no-op, not an error.

    The ledger takes leyline's file_lock, which still opens the
    ``<ledger>.lock`` sidecar there: it is the file Windows locks.
    """

    def test_watcher_append_succeeds_without_fcntl(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(_vendored_leyline_atomic_file, "fcntl", None)
        ledger = tmp_path / "state" / "ledger.json"

        write_ledger_entry(ledger, {"title": "[Deferred] A", "source": "s"})

        assert [e["title"] for e in json.loads(ledger.read_text())] == ["A"]
