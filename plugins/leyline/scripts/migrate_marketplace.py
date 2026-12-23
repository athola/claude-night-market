#!/usr/bin/env python3
"""Move an install from the claude-night-market marketplace to night-market-flow.

Claude Code has no command that renames a marketplace. An install under the
old name keeps working and keeps updating, so this is optional. Adding the
same source again keeps the old name, and both ``plugin uninstall`` and
``marketplace remove`` delete a plugin's data directory, so this copies the
data first and then moves each plugin.

The default run prints the plan. ``--apply`` carries it out. The old data
directories are kept. Restart Claude Code afterward.

Standard library only, Python 3.9+, so the file also runs on its own:

    python3 migrate_marketplace.py
    python3 migrate_marketplace.py --apply
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

OLD = "claude-night-market"
NEW = "night-market-flow"
TIMEOUT_S = 300


class MigrationError(Exception):
    """The migration cannot start, or a step of it failed."""


def _config_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _claude(*args: str) -> str:
    """Run one ``claude`` command and return its output."""
    try:
        done = subprocess.run(
            ["claude", *args],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MigrationError(f"claude {' '.join(args)}: {exc}") from exc
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()
        raise MigrationError(f"claude {' '.join(args)}: {detail}")
    return done.stdout


def _new_source(source: dict[str, Any]) -> list[str]:
    """Return the arguments that add this source again under the new name.

    A pinned ref and a sparse checkout carry over. Any other setting stops
    the migration, because losing a pin would move the user to code they
    did not choose.
    """
    kind = source.get("source")
    where, pin = {
        "directory": ("path", ""),
        "github": ("repo", "@"),
        "git": ("url", "#"),
    }.get(str(kind), ("", ""))
    carried = {"source", where, *(("ref", "sparsePaths") if pin else ())}
    unknown = sorted(set(source) - carried)
    if not where or unknown:
        raise MigrationError(
            f"Cannot carry over this marketplace source: {kind} {unknown}. "
            "Nothing was changed."
        )
    location = str(source[where])
    if pin:
        location = location.replace(f"/{OLD}", f"/{NEW}")
    if source.get("ref"):
        location += f"{pin}{source['ref']}"
    sparse = source.get("sparsePaths")
    return [location, "--sparse", *sparse] if sparse else [location]


def _is_venv(directory: str, names: list[str]) -> list[str]:
    """Name the virtual environments in a directory, for ``copytree`` to skip."""
    return [n for n in names if (Path(directory) / n / "pyvenv.cfg").exists()]


def _copy_data(plugin: str) -> str:
    """Copy one plugin's data directory to its new name and say what happened."""
    data = _config_dir() / "plugins" / "data"
    old, new = data / f"{plugin}-{OLD}", data / f"{plugin}-{NEW}"
    if not old.is_dir():
        return f"{plugin}: no saved data"
    if new.is_dir() and any(new.iterdir()):
        return f"{plugin}: {new} already has data, left as it is"
    partial = new.with_name(f"{new.name}.partial")
    shutil.rmtree(partial, ignore_errors=True)
    shutil.copytree(old, partial, symlinks=True, ignore=_is_venv)
    if new.is_dir():
        new.rmdir()
    partial.rename(new)
    skipped = _is_venv(str(old), [p.name for p in old.iterdir()])
    note = ", its virtual environment must be set up again" if skipped else ""
    return f"{plugin}: data copied to {new}{note}"


def _print_plan(
    plugins: list[dict[str, Any]], source: list[str], auto_update: bool
) -> None:
    names = ", ".join(p["id"].split("@")[0] for p in plugins) or "none"
    print(f"Marketplace {OLD} -> {NEW}, added from {' '.join(source)}")
    print(f"Plugins to move ({len(plugins)}): {names}")
    print("Saved data is copied first, and the old directories are kept.")
    if auto_update:
        print("Turn auto-update on again afterward: /plugin, Marketplaces")
    configs = _read_json(_config_dir() / "settings.json").get("pluginConfigs", {})
    for plugin_id in configs:
        if plugin_id.endswith(f"@{OLD}"):
            name = plugin_id.split("@")[0]
            print(f"Options do not move: /plugin configure {name}@{NEW} afterward")


def _apply(plugins: list[dict[str, Any]], source: list[str]) -> None:
    names = [p["id"].split("@")[0] for p in plugins]
    for name in names:
        print(_copy_data(name))
    for name in names:
        _claude("plugin", "uninstall", "--keep-data", f"{name}@{OLD}")

    # From here the old install is gone, so a failure has to say what is left.
    left: list[str] = []
    steps: list[tuple[str, ...]] = [("plugin", "marketplace", "remove", OLD)]
    steps.append(("plugin", "marketplace", "add", *source))
    for plugin, name in zip(plugins, names):
        steps.append(("plugin", "install", f"{name}@{NEW}"))
        if not plugin.get("enabled", True):
            steps.append(("plugin", "disable", f"{name}@{NEW}"))
    for step in steps:
        try:
            _claude(*step)
        except MigrationError as exc:
            print(exc, file=sys.stderr)
            left.append("claude " + " ".join(step))
    if left:
        raise MigrationError("Run these to finish:\n  " + "\n  ".join(left))
    print(f"Moved {len(names)} plugins to {NEW}. Restart Claude Code.")


def migrate(apply: bool) -> None:
    """Print the plan, and carry it out when *apply* is set."""
    known = _read_json(_config_dir() / "plugins" / "known_marketplaces.json")
    if OLD not in known:
        print(f"Nothing to migrate: {OLD} is not a configured marketplace.")
        return
    listed = json.loads(_claude("plugin", "list", "--json"))
    plugins = [p for p in listed if p["id"].endswith(f"@{OLD}")]
    source = _new_source(known[OLD]["source"])
    _print_plan(plugins, source, bool(known[OLD].get("autoUpdate")))
    scoped = [p["id"] for p in plugins if p.get("scope") != "user"]
    if scoped:
        raise MigrationError(
            "These are installed for a project, and removing the marketplace "
            "deletes their data. Move them from that project first: "
            + ", ".join(scoped)
        )
    if not apply:
        print("Nothing was changed. Run again with --apply.")
        return
    _claude("plugin", "marketplace", "update", OLD)
    manifest = Path(known[OLD]["installLocation"]) / ".claude-plugin/marketplace.json"
    name = _read_json(manifest).get("name")
    if name != NEW:
        ref = known[OLD]["source"].get("ref")
        raise MigrationError(
            f"{manifest} is still named {name}. Nothing was changed. "
            + (
                f"It is pinned to {ref}, from before the rename."
                if ref
                else "Update that copy of the repository first."
            )
        )
    _apply(plugins, source)


def main(argv: list[str] | None = None) -> int:
    """Run the command line. Returns 0, or 1 when the migration did not finish."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="carry out the plan")
    args = parser.parse_args(argv)
    try:
        migrate(args.apply)
    except MigrationError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
