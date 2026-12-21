"""Rebuild the skill history file from the JSONL execution logs.

``.history.json`` holds one outcome list per skill and no session ids.
Fixture runs once wrote into the live store (Discussion #654), and their
outcomes are still in the history, where nothing can tell them from real
runs: the homeostatic monitor reads the polluted tail and flags the skill.
The logs carry the session id, so the history is recomputed from them with
test, dogfood and fixture sessions left out. The logs themselves are not
changed; every reader of them already skips those sessions.

Dry run by default. ``--apply`` copies the current file to
``.history.json.pre-rebuild`` and replaces it under the logger's lock.

Usage: rebuild_skill_history.py [--log-dir DIR] [--apply]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

_PLUGIN = Path(__file__).resolve().parent.parent
for _path in (_PLUGIN / "src", _PLUGIN / "hooks", _PLUGIN / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from aggregate_skill_logs import is_synthetic_session

from abstract import _vendored_leyline_atomic_file as atomic_file
from abstract.paths import get_log_directory
from shared.stability import stability_gap

History = dict[str, dict[str, list]]


def _entries(log_dir: Path) -> list[dict]:
    entries = []
    for log_file in log_dir.rglob("*.jsonl"):
        for line in log_file.read_text(encoding="utf-8").splitlines():
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if (
                isinstance(entry, dict)
                and "skill" in entry
                and "outcome" in entry
                and not is_synthetic_session(entry)
            ):
                entries.append(entry)
    return sorted(entries, key=lambda e: str(e.get("timestamp", "")))


def rebuild_history(log_dir: Path) -> History:
    """Return the history the logger would have kept for the real runs."""
    history: History = defaultdict(lambda: {"accuracies": [], "durations": []})
    for entry in _entries(log_dir):
        record = history[entry["skill"]]
        record["accuracies"].append(1 if entry["outcome"] == "success" else 0)
        duration = entry.get("duration_ms")
        # The logger keeps durations only for runs it timed (#671).
        if isinstance(duration, int) and duration >= 0:
            record["durations"].append(duration)
    return dict(history)


def _summary(record: dict | None) -> str:
    runs = (record or {}).get("accuracies", [])
    return f"{len(runs)} runs, gap {stability_gap(runs):.2f}"


def main(argv: list[str] | None = None) -> int:
    """Print what a rebuild changes, and write it with ``--apply``."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--log-dir", type=Path, default=None)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)

    log_dir = args.log_dir or get_log_directory()
    history_file = log_dir / ".history.json"
    rebuilt = rebuild_history(log_dir)
    current = json.loads(history_file.read_text()) if history_file.exists() else {}

    changed = sorted(
        ref
        for ref in set(current) | set(rebuilt)
        if current.get(ref) != rebuilt.get(ref)
    )
    for ref in changed:
        print(f"{ref}: {_summary(current.get(ref))} -> {_summary(rebuilt.get(ref))}")
    print(f"{len(changed)} of {len(set(current) | set(rebuilt))} skills change.")

    if not args.apply:
        print("Dry run. Pass --apply to write it.")
        return 0
    with atomic_file.file_lock(history_file):
        if history_file.exists():
            shutil.copy2(history_file, log_dir / ".history.json.pre-rebuild")
        atomic_file.write_atomic(
            history_file, json.dumps(rebuilt, indent=None, separators=(",", ":"))
        )
    print(f"Wrote {history_file}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
