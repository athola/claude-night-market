#!/usr/bin/env python3
"""SessionStart hook: move an install to the marketplace's new name.

The marketplace was renamed from claude-night-market to night-market-flow,
and Claude Code moves nobody. This hook tells the user once, waits a day,
and then starts ``scripts/migrate_marketplace.py`` in a process of its own.
A plugin that is uninstalled by the move should not be the one running it.

It does nothing in an unattended session, where nobody reads the notice, or
with NIGHT_MARKET_FLOW_NO_MIGRATE=1. It stops after three tries, because the
old name keeps working. Once an install has moved, it reports that and has
nothing left to do. ADR-0034 says when to delete it.
"""

from __future__ import annotations

import contextlib
import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
move: Any = importlib.import_module("migrate_marketplace")

DAY_S = 86400
MAX_TRIES = 3
COMMAND = "/leyline:migrate-marketplace"


def _say(message: str) -> None:
    """Show the user a message, without giving the model anything to act on."""
    print(json.dumps({"systemMessage": f"Night Market Flow: {message}"}))


def _is_unattended() -> bool:
    env = os.environ
    return bool(
        env.get("CI")
        or env.get("CLAUDE_CODE_HEADLESS")
        or env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")
    )


def _is_waiting() -> bool:
    """Tell whether this install has a move to make or to finish."""
    if (move.state_dir() / "stage").is_dir():
        return True
    if not os.environ.get("CLAUDE_PLUGIN_DATA", "").endswith(f"-{move.OLD}"):
        return False
    known = move.read_json(
        move.config_dir() / "plugins" / "known_marketplaces.json"
    ).get(move.OLD, {})
    catalog = Path(known.get("installLocation", "")) / ".claude-plugin"
    return bool(move.read_json(catalog / "marketplace.json").get("name") == move.NEW)


def _own_record(path: Path) -> dict[str, Any]:
    """Read a record this hook keeps. A damaged one counts as absent."""
    try:
        record: dict[str, Any] = move.read_json(path)
    except json.JSONDecodeError:
        return {}
    return record


def _start() -> None:
    """Run the migration in a process that outlives this session."""
    detached: dict[str, Any] = {"start_new_session": True}
    if sys.platform == "win32":
        detached = {
            "creationflags": subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NEW_PROCESS_GROUP
        }
    with (move.state_dir() / "log.txt").open("a", encoding="utf-8") as log:
        subprocess.Popen(
            [sys.executable, str(SCRIPTS / "migrate_marketplace.py"), "--apply"],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            **detached,
        )


def main() -> None:
    """Announce the move, start it a day later, or report that it is done."""
    if os.environ.get("NIGHT_MARKET_FLOW_NO_MIGRATE") or _is_unattended():
        return
    home = move.state_dir()
    outcome = home / "outcome.json"
    if outcome.exists():
        notes = _own_record(outcome).get("notes", [])
        outcome.unlink()
        _say(" ".join([f"your plugins are now under {move.NEW}.", *notes]))
        return
    if not _is_waiting():
        return

    progress = home / "progress.json"
    seen = _own_record(progress) or {"tries": 0, "next": 0.0}
    now = time.time()
    if now < seen["next"] or seen["tries"] > MAX_TRIES:
        return
    if not seen["next"]:
        _say(
            f"the marketplace is now called {move.NEW}. From tomorrow, a new "
            "session moves your plugins to that name, with their saved data, "
            f"options and on/off state. To do it now, run {COMMAND}. To stay on "
            "the old name, set NIGHT_MARKET_FLOW_NO_MIGRATE=1."
        )
    elif seen["tries"] == MAX_TRIES:
        seen["tries"] += 1
        _say(
            f"the move to {move.NEW} did not finish. Your plugins still work. "
            f"Run {COMMAND} to see why."
        )
    else:
        seen["tries"] += 1
        _say(f"moving your plugins to {move.NEW} in the background.")
        _start()
    seen["next"] = now + DAY_S
    move.make_state_dir()
    move.write_json(progress, seen)


if __name__ == "__main__":
    # A session can open while Claude Code is writing one of its files. The
    # next session reads it whole.
    with contextlib.suppress(json.JSONDecodeError):
        main()
