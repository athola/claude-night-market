"""Recent skill executions for /pensive:skill-history.

Lists entries from the logs abstract's skill hooks write, newest first,
skipping test, dogfood and fixture sessions. See skill_review.py for what
an entry's outcome and duration measure.

Standard library only, Python 3.9. Run it as a module from the plugin root:

Usage: python3 -m scripts.skill_history
           [--plugin NAME] [--skill REF] [--last 1h|24h|7d]
           [--failures-only] [--context] [--limit N]
           [--format text|json] [--log-dir DIR]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from scripts.skill_review import default_log_dir, is_real_entry

_WINDOW = re.compile(r"^(\d+)([mhd])$")
_UNITS = {"m": "minutes", "h": "hours", "d": "days"}


def _window(text: str) -> timedelta:
    match = _WINDOW.match(text)
    if not match:
        raise argparse.ArgumentTypeError(f"expected e.g. 30m, 24h or 7d, got {text!r}")
    return timedelta(**{_UNITS[match.group(2)]: int(match.group(1))})


def _when(entry: dict[str, Any]) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(entry.get("timestamp", "")))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def executions(log_dir: Path, since: datetime | None) -> list[dict[str, Any]]:
    """Return real entries at or after ``since``, newest first."""
    rows = []
    for log_file in log_dir.rglob("*.jsonl"):
        # A day file holds that UTC day's runs, so older days are skipped unread.
        if since is not None and log_file.stem < f"{since:%Y-%m-%d}":
            continue
        text = log_file.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            when = _when(entry) if is_real_entry(entry) else None
            if when is not None and (since is None or when >= since):
                rows.append(entry)
    return sorted(rows, key=lambda e: str(e["timestamp"]), reverse=True)


def _line(entry: dict[str, Any], context: bool) -> str:
    ms = entry.get("duration_ms")
    parts = [
        entry["timestamp"][:19].replace("T", " "),
        entry["skill"],
        "ok" if entry["outcome"] == "success" else "FAIL",
        f"{ms}ms" if isinstance(ms, int) else "untimed",
    ]
    if entry.get("error"):
        parts.append(str(entry["error"])[:200])
    text = "  ".join(parts)
    if context:
        ctx = entry.get("context") or {}
        text += (
            f"\n    session {ctx.get('session_id', '?')}  input {ctx.get('tool_input')}"
        )
    return text


def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
    """Print the executions the arguments select."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plugin")
    parser.add_argument("--skill")
    parser.add_argument("--last", type=_window)
    parser.add_argument("--failures-only", action="store_true")
    parser.add_argument("--context", action="store_true")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--log-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    log_dir = args.log_dir or default_log_dir()
    since = (now or datetime.now(timezone.utc)) - args.last if args.last else None
    rows = executions(log_dir, since) if log_dir.is_dir() else []
    if args.plugin:
        rows = [r for r in rows if r["skill"].split(":", 1)[0] == args.plugin]
    if args.skill:
        rows = [r for r in rows if r["skill"] == args.skill]
    if args.failures_only:
        rows = [r for r in rows if r["outcome"] != "success"]

    if args.format == "json":
        print(json.dumps(rows, indent=2))
    elif not rows:
        print("No matching skill executions.")
    else:
        print("\n".join(_line(r, args.context) for r in rows[: args.limit]))
        if len(rows) > args.limit:
            print(f"... {len(rows) - args.limit} more; raise --limit to see them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
