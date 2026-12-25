"""Shared test fixtures for herald plugin."""

from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def _no_inherited_settings(monkeypatch):
    """Clear the developer's own herald settings for every test.

    An exported ``DOUBLE_SHOT_LATTE_JUDGE_CMD`` would otherwise replace the
    judge these tests stub, and an exported webhook is a real one.
    """
    for name in list(os.environ):
        if name.startswith("DOUBLE_SHOT_LATTE_"):
            monkeypatch.delenv(name)
    monkeypatch.delenv("CLAUDE_HOOK_JUDGE_MODE", raising=False)
    monkeypatch.delenv("RELEASE_WEBHOOK_URL", raising=False)
