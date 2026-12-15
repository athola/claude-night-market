#!/usr/bin/env python3
"""Report captures the drain has not routed, in every palace index found.

The capture index is gitignored local state (#1067), so the commit
carries what the drain promoted, never the index itself. This gate
reports ``pending`` entries in the checkout's index and in each
installed palace's index under ``CLAUDE_CONFIG_DIR`` (or ``~/.claude``).
From a checkout, the plugin's own index is not where the capture hooks
write, so reading it alone reported nothing, ever.

It exits 0. The installed index is personal web-capture state, and a
commit in this repository should not wait on it. ``--strict`` exits 1
while any index holds pending entries, for a setup that wants the block.

It runs after the promote and prune-orphans cycles in
``precommit_palace_maintenance.sh``, which resolve everything they can.
What survives is the promoter's ``hold`` case: a capture whose score sits
below the promote threshold that is neither stale enough to archive nor
orphaned. No amount of re-running the drain moves it. It needs a call
from a person, and this gate is where that call gets asked for.

Read-only and deterministic: it reports and exits, and never edits the
index.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from memory_palace.corpus.index_analytics import (
    INERT_ROUTING_TYPE,
    load_capture_index,
)
from memory_palace.paths import persistent_root as _persistent_root

DEFAULT_INDEX = (
    _persistent_root(Path(__file__).resolve().parents[1])
    / "hooks"
    / "memory-palace-index.yaml"
)

# Keys listed before the report truncates. A backlog the size of the one
# drained in 2ed3737b (47 entries) would otherwise bury the remediation
# line under its own output.
MAX_LISTED = 10

_DRAIN_COMMAND = (
    "    cd plugins/memory-palace && uv run python scripts/memory_palace_cli.py "
    "index promote --apply --top 0"
)


def pending_keys(index: dict) -> list[str]:
    """Return the keys of entries the drain has not routed.

    Keyed on ``routing_type`` alone. ``index_analytics._is_inert`` also
    requires the default maturity and importance score, which describes
    a capture nothing has touched. An entry that was scored but never
    routed is not inert by that definition and is still work the drain
    owes, so this gate uses the looser test. A missing ``routing_type``
    counts as pending: entries predate the field, and reading absence as
    "already routed" would let the backlog back in through the gap.
    """
    return sorted(
        key
        for key, entry in index.get("entries", {}).items()
        if entry.get("routing_type", INERT_ROUTING_TYPE) == INERT_ROUTING_TYPE
    )


def installed_indexes(config_dir: Path) -> list[Path]:
    """Return the capture index of each installed memory-palace."""
    pattern = "plugins/data/memory-palace-*/hooks/memory-palace-index.yaml"
    return sorted(config_dir.glob(pattern))


def _config_dir() -> Path:
    """Return the Claude Code config directory the host uses."""
    configured = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(configured) if configured else Path.home() / ".claude"


def _report(path: Path, pending: list[str]) -> None:
    """Print one index's pending entries and how to clear them."""
    count = len(pending)
    noun = "entry" if count == 1 else "entries"
    print(
        f"[memory-palace] {path}: {count} pending {noun} not drained.",
        file=sys.stderr,
    )
    for key in pending[:MAX_LISTED]:
        print(f"    {key}", file=sys.stderr)
    if count > MAX_LISTED:
        print(f"    ... and {count - MAX_LISTED} more", file=sys.stderr)
    print("\n  Drain them:", file=sys.stderr)
    print(_DRAIN_COMMAND, file=sys.stderr)
    print(
        "\n  What survives the drain is held on purpose: middling score, "
        "not stale,\n  not orphaned. Score or archive those with "
        "Skill(memory-palace:palace-index-curator).",
        file=sys.stderr,
    )


def main(argv: list[str] | None = None) -> int:
    """Report undrained captures. Exit 1 only with --strict and a backlog."""
    parser = argparse.ArgumentParser(description="Report undrained captures.")
    parser.add_argument(
        "index_path",
        nargs="?",
        help="Capture index to check (default: the plugin's own and each "
        "installed palace's).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit 1 while any index checked holds pending entries.",
    )
    args = parser.parse_args(argv)

    if args.index_path:
        paths = [Path(args.index_path)]
    else:
        paths = [DEFAULT_INDEX, *installed_indexes(_config_dir())]

    backlog = False
    seen: set[Path] = set()
    for path in paths:
        # A tree without the capture corpus has nothing to drain. The
        # prune guard (test_index_prune_cli_guard) establishes that such
        # a tree must not fail the commit.
        if not path.exists() or path.resolve() in seen:
            continue
        seen.add(path.resolve())
        pending = pending_keys(load_capture_index(path))
        if pending:
            _report(path, pending)
            backlog = True

    return 1 if args.strict and backlog else 0


if __name__ == "__main__":
    raise SystemExit(main())
