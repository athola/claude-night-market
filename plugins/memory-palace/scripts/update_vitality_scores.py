#!/usr/bin/env python3
"""Decay vitality scores and surface tending queues."""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any

import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = SCRIPT_DIR.parent
DEFAULT_FILE = PLUGIN_ROOT / "data" / "indexes" / "vitality-scores.yaml"
DEFAULT_QUEUE_FILE = PLUGIN_ROOT / "data" / "indexes" / "vitality-tending-queue.json"


def load_vitality(path: Path) -> dict[str, Any]:
    """Load vitality scores YAML into a dictionary."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        return {}
    return data


def _is_evergreen(payload: dict[str, Any]) -> bool:
    maturity = payload.get("maturity") or payload.get("state")
    return isinstance(maturity, str) and maturity.lower() == "evergreen"


def _persist_queue(queue: dict[str, Any], queue_path: Path) -> None:
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    queue_path.write_text(json.dumps(queue, indent=2) + "\n", encoding="utf-8")


def _parse_mark(last_recomputed: str | dt.datetime | None) -> dt.datetime | None:
    if not last_recomputed:
        return None
    if isinstance(last_recomputed, dt.datetime):
        last = last_recomputed
        return last if last.tzinfo else last.replace(tzinfo=dt.timezone.utc)
    try:
        last = dt.datetime.fromisoformat(str(last_recomputed).replace("Z", "+00:00"))
    except ValueError:
        return None
    if last.tzinfo is None:
        last = last.replace(tzinfo=dt.timezone.utc)
    return last


def next_recompute_mark(last_recomputed: str | None, now: dt.datetime) -> str:
    """Advance the mark by the whole days ``effective_decay`` charged.

    Storing ``now`` would discard the part of a day past the last
    boundary on every run: runs 47 hours apart would decay one day each.
    Without a usable prior mark there is nothing to carry, so ``now``
    becomes the baseline.
    """
    last = _parse_mark(last_recomputed)
    if last is None:
        return now.isoformat()
    elapsed_days = max((now - last).days, 0)
    return (last + dt.timedelta(days=elapsed_days)).isoformat()


def effective_decay(
    rate_per_day: int, last_recomputed: str | None, now: dt.datetime
) -> int:
    """Decay scaled by whole days elapsed since the last recompute.

    Commits in this repo arrive in bursts then go quiet, so decay tracks
    wall-clock time rather than invocation count. Returns 0 when there
    is no prior timestamp or less than a full day has elapsed, so bursty
    same-day runs do not over-decay. Otherwise returns
    ``rate_per_day * elapsed_days``.
    """
    last = _parse_mark(last_recomputed)
    if last is None:
        return 0
    elapsed_days = (now - last).days
    if elapsed_days <= 0:
        return 0
    return rate_per_day * elapsed_days


def decay_entries(
    data: dict[str, Any], decay: int, recomputed_at: str | None = None
) -> dict[str, Any]:
    """Apply decay to vitality entries and build tending queue.

    ``recomputed_at`` is the mark stored as ``last_recomputed``. It
    defaults to the run time.
    """
    entries = data.get("entries", {})
    stale_threshold = data.get("metadata", {}).get("stale_threshold", 10)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    queue: dict[str, list[str]] = {"stale": [], "probation_overdue": []}

    for entry_id, payload in entries.items():
        if _is_evergreen(payload):
            continue
        vitality = int(payload.get("vitality", 0)) - decay
        vitality = max(vitality, 0)
        payload["vitality"] = vitality
        payload["history"] = payload.get("history", [])
        payload["history"].append({"event": "decay", "delta": -decay, "at": now})
        if vitality < stale_threshold:
            queue["stale"].append(entry_id)

        state = payload.get("state", "")
        last_accessed = payload.get("last_accessed")
        if state == "probation" and last_accessed:
            last_dt = _parse_mark(last_accessed)
            overdue_days = 14
            if (
                last_dt is not None
                and (dt.datetime.now(dt.timezone.utc) - last_dt).days >= overdue_days
            ):
                queue["probation_overdue"].append(entry_id)

    metadata = data.setdefault("metadata", {})
    metadata["last_recomputed"] = recomputed_at or now
    return queue


def main() -> None:
    """Update vitality scores and emit queue summaries."""
    parser = argparse.ArgumentParser(
        description="Update vitality scores and emit tending queues"
    )
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE)
    parser.add_argument("--decay", type=int, default=None, help="Override decay amount")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--queue-file",
        type=Path,
        default=DEFAULT_QUEUE_FILE,
        help="Optional path to write tending queue JSON output.",
    )
    args = parser.parse_args()

    data = load_vitality(args.file)
    metadata = data.get("metadata", {})
    rate = metadata.get("decay_per_day", 1)
    last_recomputed = metadata.get("last_recomputed")
    now = dt.datetime.now(dt.timezone.utc)

    # Manual --decay overrides the time-based amount. Otherwise scale by
    # elapsed days so bursty same-day commits are a no-op.
    decay = (
        args.decay
        if args.decay is not None
        else effective_decay(rate, last_recomputed, now)
    )

    # Persist only when something actually changed: an entry that really
    # decayed, or a first-run bootstrap recording the baseline timestamp.
    #
    # Elapsed time alone is not a change. With no decayable entries the
    # only field that moves is ``last_recomputed``, and the pre-commit
    # maintenance hook re-stages any file whose bytes moved. That
    # bump then rides into whatever unrelated commit runs first that day
    # (#605), and resists reverting because the next commit regenerates
    # it (#611).
    bootstrap = last_recomputed is None
    decayable = any(
        not _is_evergreen(payload)
        for payload in data.get("entries", {}).values()
        if isinstance(payload, dict)
    )
    changed = bootstrap or (decay > 0 and decayable)

    queue = decay_entries(data, decay, next_recompute_mark(last_recomputed, now))

    if not args.dry_run and changed:
        args.file.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        if args.queue_file:
            _persist_queue(queue, Path(args.queue_file))
    print(json.dumps({"decay": decay, "queue": queue, "changed": changed}, indent=2))


if __name__ == "__main__":
    main()
