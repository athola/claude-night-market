"""Contract tests: degraded-mode stubs must match the real interfaces.

research_interceptor swaps these stubs in when memory_palace cannot be
imported. A stub method the real class lacks is dead, and a real method
the interceptor calls but the stub lacks raises AttributeError in
degraded mode, where a broad except turns it into a warning per call.
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../hooks"))

from memory_palace.lifecycle.autonomy_state import AutonomyStateStore
from shared import fallback_stubs


def _public_methods(cls: type) -> set[str]:
    return {n for n in vars(cls) if not n.startswith("_") and callable(getattr(cls, n))}


@pytest.mark.unit
def test_autonomy_store_stub_methods_exist_on_real_class() -> None:
    stub = _public_methods(fallback_stubs.AutonomyStateStore)
    assert stub <= _public_methods(AutonomyStateStore)


@pytest.mark.unit
def test_autonomy_store_stub_accepts_interceptor_calls() -> None:
    store = fallback_stubs.AutonomyStateStore()
    store.build_profile(config_level=None)
    store.record_decision(auto_approved=True, flagged=False, blocked=False, domains=[])
