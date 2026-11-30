"""Insight deduplication registry.

Accepts findings from any source, deduplicates via
content hashing with 30-day staleness expiry, and
persists state to disk.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

if sys.platform != "win32":
    import fcntl

from insight_types import Finding, finding_hash

STALENESS_DAYS = 30
#: A claim no session recorded or released within this long was left by a
#: session that died between claiming and posting.
CLAIM_TTL = timedelta(hours=1)


class InsightRegistry:
    """Tracks posted insights and prevents duplicates.

    Several sessions can stop at once and each Stop hook holds its own
    registry, so every read and every write goes back to the file. A copy
    held from start-up would post what another session just posted, and
    writing it back would erase that session's record. A post sits between
    the check and the record, so a poster claims the finding under a file
    lock first, and a second session that arrives during the post sees the
    claim.
    """

    def __init__(self, state_path: Path | None = None):
        self._path = state_path or (
            Path.home() / ".claude" / "skills" / "discussions" / "insights_posted.json"
        )
        self._state: dict = {"posted_hashes": {}, "last_snapshot": {}}
        self._load()

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        """Hold an exclusive lock on a sidecar file for a read-modify-write."""
        if sys.platform == "win32":  # no flock; this registry is unlocked there
            yield
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path.with_name(self._path.name + ".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def _load(self) -> None:
        if self._path.exists():
            try:
                self._state = json.loads(self._path.read_text())
            except (json.JSONDecodeError, OSError) as exc:
                # Read as empty, every finding posts again: say so.
                print(
                    f"insight registry {self._path} is unreadable ({exc}); "
                    "treating it as empty",
                    file=sys.stderr,
                )
        # Ensure required keys
        self._state.setdefault("posted_hashes", {})
        self._state.setdefault("last_snapshot", {})

    def _save(self) -> None:
        # A reader that meets a half-written file loads nothing and reposts
        # every finding, so the new state lands by rename.
        self._path.parent.mkdir(parents=True, exist_ok=True)
        staging = self._path.with_name(f"{self._path.name}.{os.getpid()}.tmp")
        staging.write_text(json.dumps(self._state, indent=2))
        os.replace(staging, self._path)

    def check_local(self, finding: Finding) -> str:
        """Check if a finding is a local duplicate.

        Returns:
            "skip" if already posted and not stale,
            "create" if new or stale.

        """
        self._load()
        h = finding_hash(finding)
        entry = self._state["posted_hashes"].get(h)
        if entry is None:
            return "create"
        if entry.get("pending"):
            return "create" if self._claim_expired(entry) else "skip"

        posted_at = entry.get("posted_at", "")
        if self._is_stale(posted_at):
            return "create"

        return "skip"

    def claim(self, finding: Finding) -> bool:
        """Reserve a finding before posting it. False if it is posted or claimed."""
        with self._locked():
            if self.check_local(finding) == "skip":
                return False
            self._state["posted_hashes"][finding_hash(finding)] = {
                "pending": True,
                "claimed_at": datetime.now(timezone.utc).isoformat(),
                "type": finding.type,
                "summary": finding.summary,
            }
            self._save()
            return True

    def release(self, finding: Finding) -> None:
        """Drop this session's claim after a failed post, so a later run retries."""
        with self._locked():
            self._load()
            h = finding_hash(finding)
            if self._state["posted_hashes"].get(h, {}).get("pending"):
                del self._state["posted_hashes"][h]
                self._save()

    def record_posted(self, finding: Finding, url: str) -> None:
        """Record that a finding was posted."""
        with self._locked():
            self._load()
            h = finding_hash(finding)
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            self._state["posted_hashes"][h] = {
                "url": url,
                "posted_at": today,
                "type": finding.type,
                "summary": finding.summary,
            }
            self._save()

    def save_snapshot(self, snapshot: dict) -> None:
        """Save a metrics snapshot for delta comparison."""
        with self._locked():
            self._load()
            self._state["last_snapshot"] = snapshot
            self._save()

    def load_snapshot(self) -> dict[str, Any]:
        """Load the last metrics snapshot."""
        self._load()
        result: dict[str, Any] = self._state.get("last_snapshot", {})
        return result

    @staticmethod
    def _claim_expired(entry: dict[str, Any]) -> bool:
        try:
            claimed = datetime.fromisoformat(entry.get("claimed_at", ""))
        except ValueError:
            return True
        return datetime.now(timezone.utc) - claimed > CLAIM_TTL

    @staticmethod
    def _is_stale(posted_at: str, max_age_days: int = STALENESS_DAYS) -> bool:
        if not posted_at:
            return True
        try:
            posted_date = datetime.strptime(posted_at, "%Y-%m-%d").replace(
                tzinfo=timezone.utc
            )
            age = (datetime.now(timezone.utc) - posted_date).days
            return age > max_age_days
        except ValueError:
            return True
