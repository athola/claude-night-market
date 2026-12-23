"""Stuck detection via screenshot diffing.

Compares consecutive screenshot hashes to detect when the UI
hasn't changed between iterations, indicating a failed action
or unresponsive application.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


class ScreenshotTracker:
    """Track screenshot similarity across agent loop iterations.

    Uses SHA-256 hashes of the base64 screenshot data to detect
    identical consecutive screenshots without storing full images.
    """

    def __init__(self) -> None:
        self.stuck_count: int = 0
        self._last_hash: str | None = None

    @property
    def identical_run(self) -> int:
        """Identical screenshots in the current run, the first one included.

        ``stuck_count`` counts repeats, so a run of N frames has N - 1.
        """
        if self._last_hash is None:
            return 0
        return self.stuck_count + 1

    def record(self, screenshot_b64: str) -> bool:
        """Record a screenshot and return True if stuck.

        Args:
            screenshot_b64: Base64-encoded screenshot data.

        Returns:
            True if this screenshot is identical to the previous one.
        """
        current_hash = hashlib.sha256(screenshot_b64.encode("ascii")).hexdigest()

        is_stuck = self._last_hash is not None and current_hash == self._last_hash

        if is_stuck:
            self.stuck_count += 1
        else:
            self.stuck_count = 0

        self._last_hash = current_hash
        return is_stuck


@dataclass
class StuckPolicy:
    """Policy for handling stuck state in the agent loop."""

    max_stuck: int = 3

    def __post_init__(self) -> None:
        if self.max_stuck < 1:
            msg = f"max_stuck must be at least 1, got {self.max_stuck}"
            raise ValueError(msg)

    def should_abort(self, stuck_count: int) -> bool:
        """Return True once ``max_stuck`` identical screenshots have been seen.

        ``stuck_count`` counts repeats, so N identical screenshots give N - 1.
        """
        return stuck_count + 1 >= self.max_stuck
