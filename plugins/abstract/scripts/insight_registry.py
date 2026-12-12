"""Insight deduplication registry.

Accepts findings from any source, deduplicates via
content hashing with 30-day staleness expiry, and
persists state to disk.
"""

from __future__ import annotations

import importlib
import json
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from insight_types import Finding, finding_hash

_src = Path(__file__).resolve().parent.parent / "src"
if str(_src) not in sys.path:
    sys.path.insert(0, str(_src))
_atomic_file = importlib.import_module("abstract._vendored_leyline_atomic_file")
_paths = importlib.import_module("abstract.paths")

STALENESS_DAYS = 30
#: A claim no session recorded or released within this long was left by a
#: session that died between claiming and posting.
CLAIM_TTL = timedelta(hours=1)


def _well_formed(loaded: object) -> bool:
    """The file, its hash table, each entry and the snapshot are objects."""
    if not isinstance(loaded, dict):
        return False
    hashes = loaded.get("posted_hashes", {})
    return (
        isinstance(hashes, dict)
        and all(isinstance(entry, dict) for entry in hashes.values())
        and isinstance(loaded.get("last_snapshot", {}), dict)
    )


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
        self._path = state_path or (_paths.get_config_dir() / "insights_posted.json")
        # Claims this session holds, so a release never drops another's.
        self._claim_ids: dict[str, str] = {}
        self._state: dict = {"posted_hashes": {}, "last_snapshot": {}}
        self._load()

    def _load(self) -> None:
        if self._path.exists():
            try:
                loaded = json.loads(self._path.read_text())
            except (json.JSONDecodeError, OSError) as exc:
                loaded, problem = {}, str(exc)
            else:
                problem = "" if _well_formed(loaded) else "not the expected objects"
            if problem:
                # Read as empty, every finding posts again: say so.
                print(
                    f"insight registry {self._path} is unreadable ({problem}); "
                    "treating it as empty",
                    file=sys.stderr,
                )
                loaded = {}
            self._state = loaded
        # Ensure required keys
        self._state.setdefault("posted_hashes", {})
        self._state.setdefault("last_snapshot", {})

    def _save(self) -> None:
        # A reader that meets a half-written file loads nothing and reposts
        # every finding, so the new state lands by rename.
        self._path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_file.write_atomic(
            self._path, json.dumps(self._state, indent=2), mode=None
        )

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
        with _atomic_file.file_lock(self._path):
            if self.check_local(finding) == "skip":
                return False
            claim_id = uuid.uuid4().hex
            self._claim_ids[finding_hash(finding)] = claim_id
            self._state["posted_hashes"][finding_hash(finding)] = {
                "pending": True,
                "claim_id": claim_id,
                "claimed_at": datetime.now(timezone.utc).isoformat(),
                "type": finding.type,
                "summary": finding.summary,
            }
            self._save()
            return True

    def release(self, finding: Finding) -> None:
        """Drop this session's claim after a failed post, so a later run retries."""
        with _atomic_file.file_lock(self._path):
            self._load()
            h = finding_hash(finding)
            entry = self._state["posted_hashes"].get(h, {})
            # An expired claim may have been taken over; that one is not ours.
            # A claim this session never made has no id here to match.
            mine = self._claim_ids.pop(h, None)
            if (
                mine is not None
                and entry.get("pending")
                and entry.get("claim_id") == mine
            ):
                del self._state["posted_hashes"][h]
                self._save()

    def record_posted(self, finding: Finding, url: str) -> None:
        """Record that a finding was posted."""
        with _atomic_file.file_lock(self._path):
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
        with _atomic_file.file_lock(self._path):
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
        # The file is hand-editable: a non-string or unparsable time is an
        # expired claim, and a time with no zone was written as UTC.
        try:
            claimed = datetime.fromisoformat(entry.get("claimed_at", ""))
        except (TypeError, ValueError):
            return True
        if claimed.tzinfo is None:
            claimed = claimed.replace(tzinfo=timezone.utc)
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
        except (TypeError, ValueError):
            return True
