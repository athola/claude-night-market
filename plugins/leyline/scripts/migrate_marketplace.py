#!/usr/bin/env python3
"""Move an install from the claude-night-market marketplace to night-market-flow.

Claude Code has no command that renames a marketplace. An install under the
old name keeps working and updating, which makes this optional.

    python3 migrate_marketplace.py            # print the plan
    python3 migrate_marketplace.py --apply    # carry it out

The new install is proven before the old one is retired:

1. A local copy of the marketplace is added under the new name. Claude Code
   refuses to add the repository itself while the old name is registered.
2. Each plugin's data directory is renamed, and the old name becomes a link
   to it. An open session keeps writing to the same place.
3. Each plugin is installed under the new name with its options and its
   enabled state, and then checked.
4. The old plugins and the old marketplace are removed.
5. The new marketplace is pointed at the real source.

Every step looks at what is already true. A run that was cut short is
finished by running it again. Claude Code makes every change to its own
settings. ADR-0034 has the reasons and the tests behind the order.

Standard library only, Python 3.9+: the file also runs on its own.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

OLD = "claude-night-market"
NEW = "night-market-flow"
COMMAND_TIMEOUT_S = 300
#: A lock this old belongs to a run that was killed, whoever holds its pid now.
STALE_LOCK_S = 1800

Json = dict[str, Any]


class MigrationError(Exception):
    """The migration cannot start, or could not finish."""


def config_dir() -> Path:
    """Return Claude Code's configuration directory."""
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def state_dir() -> Path:
    """Return where this keeps its lock, its staged copy and its outcome."""
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(base) / NEW


def make_state_dir() -> Path:
    """Create the state directory, readable by the user alone, and return it.

    It holds a copy of the user's settings and the marketplace URL.
    """
    path = state_dir()
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def read_json(path: Path) -> Json:
    """Return a JSON object from *path*, or an empty one when it is absent."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _plugins_file(name: str) -> Json:
    return read_json(config_dir() / "plugins" / name)


def _name(plugin_id: str) -> str:
    return plugin_id.partition("@")[0]


def _redact(text: str, args: tuple[str, ...] = ()) -> str:
    """Hide URL credentials, and the option values in *args*, from *text*."""
    for flag, pair in zip(args, args[1:]):
        key, _, value = pair.partition("=")
        if flag == "--config" and value:
            text = text.replace(pair, f"{key}=***").replace(value, "***")
    return re.sub(r"://[^/\s@]+@", "://***@", text)


def _claude(*args: str, cwd: Path | None = None) -> str:
    """Run one ``claude plugin`` command and return its output."""
    program = shutil.which("claude")
    if program is None:
        raise MigrationError("The claude command is not on PATH.")
    shown = "claude plugin " + " ".join(args)
    try:
        done = subprocess.run(
            [program, "plugin", *args],
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_S,
            stdin=subprocess.DEVNULL,
            cwd=cwd or Path.home(),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MigrationError(_redact(f"{shown}: {exc}", args)) from exc
    if done.returncode != 0:
        said = (done.stderr or done.stdout).strip()
        raise MigrationError(_redact(f"{shown}: {said}", args))
    return done.stdout


def _listed(marketplace: str) -> dict[str, Json]:
    """Return the plugins installed from *marketplace*, by plugin name."""
    rows = json.loads(_claude("list", "--json"))
    return {_name(r["id"]): r for r in rows if r["id"].endswith(f"@{marketplace}")}


def add_arguments(source: Json) -> list[str]:
    """Return the arguments that add *source* under the new name.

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
            f"Cannot carry over this marketplace source: {kind} {unknown}."
        )
    location = str(source[where])
    if pin:
        location = location.replace(f"/{OLD}", f"/{NEW}")
    if source.get("ref"):
        location += f"{pin}{source['ref']}"
    sparse = source.get("sparsePaths")
    return [location, "--sparse", *sparse] if sparse else [location]


# ---------- Saved data ----------


def _is_venv(directory: str, names: list[str]) -> list[str]:
    """Name the virtual environments in a directory, for ``copytree`` to skip."""
    return [n for n in names if (Path(directory) / n / "pyvenv.cfg").exists()]


def _is_empty(directory: Path) -> bool:
    return not any(directory.iterdir())


def share_data(plugin: str) -> str | None:
    """Give a plugin's data its new name and leave the old name as a link.

    Both names then reach the same files. A session that is still open
    loses nothing, and an uninstall under the old name removes only the
    link. Where links are not allowed, as on some Windows setups, the data
    is copied instead. Returns a note when there is something to tell.
    """
    data = config_dir() / "plugins" / "data"
    old, new = data / f"{plugin}-{OLD}", data / f"{plugin}-{NEW}"
    if old.is_symlink():
        return None
    if old.is_dir() and new.is_dir():
        if not _is_empty(new) and not _is_empty(old):
            return f"{plugin}: both names hold data, so each was left as it is"
        (new if _is_empty(new) else old).rmdir()
    if old.is_dir():
        old.rename(new)
    new.mkdir(parents=True, exist_ok=True)
    try:
        old.symlink_to(new.name, target_is_directory=True)
    except OSError:
        if _is_empty(new):
            return None
        new.rename(old)
        # Under another name until it is whole: a run that finds data under
        # both names leaves both as they are.
        part = data / f"{new.name}.part"
        shutil.rmtree(part, ignore_errors=True)
        shutil.copytree(old, part, symlinks=True, ignore=_is_venv)
        part.rename(new)
        return f"{plugin}: data copied, because links are not allowed here"
    return None


# ---------- The plan ----------


class Plan:
    """What is installed under the old name, and how to add the new one."""

    def __init__(self) -> None:
        self.stage = state_dir() / "stage"
        known = _plugins_file("known_marketplaces.json")
        self.registered = OLD in known
        self.staged = self._is_stage(known.get(NEW, {}))
        self.has_new = NEW in known
        self.new_source = known.get(NEW, {}).get("source", {})
        # Removing the old marketplace removes its entry. The source is kept
        # beside the staged copy until the last step needs it.
        self.entry = known.get(OLD) or read_json(state_dir() / "source.json")
        self.plugins = _listed(OLD) if self.registered else {}

    def _is_stage(self, entry: Json) -> bool:
        return entry.get("source", {}).get("path") == str(self.stage)

    @property
    def finished(self) -> bool:
        """True when nothing is left under the old name or on the local copy."""
        return not self.registered and not self.staged

    @property
    def catalog(self) -> Path:
        """The checkout Claude Code keeps for the old marketplace."""
        return Path(self.entry["installLocation"])

    def options(self, plugin: str) -> list[str]:
        """Return ``--config`` arguments for a plugin's saved options.

        None of these is a secret. Claude Code keeps those elsewhere.
        """
        configs = read_json(config_dir() / "settings.json").get("pluginConfigs", {})
        saved = configs.get(f"{plugin}@{OLD}", {}).get("options", {})
        arguments = []
        for key, value in saved.items():
            text = value if isinstance(value, str) else json.dumps(value)
            arguments += ["--config", f"{key}={text}"]
        return arguments

    def check(self) -> None:
        """Raise when the move cannot be completed, before anything changes."""
        expected = add_arguments(self.entry["source"])
        if not self.registered:
            return
        if (
            self.has_new
            and not self.staged
            and add_arguments(self.new_source) != expected
        ):
            raise MigrationError(
                f"{NEW} is already added from a different source than {OLD}. "
                "Nothing was moved."
            )
        manifest = read_json(self.catalog / ".claude-plugin" / "marketplace.json")
        if manifest.get("name") != NEW:
            ref = self.entry["source"].get("ref")
            raise MigrationError(
                f"{self.catalog} is still named {manifest.get('name')}. "
                + (
                    f"It is pinned to {ref}, from before the rename."
                    if ref
                    else "Update that copy of the repository first."
                )
            )
        installs = _plugins_file("installed_plugins.json").get("plugins", {})
        scoped = [
            f"{plugin_id} ({row.get('projectPath', row.get('scope'))})"
            for plugin_id, rows in installs.items()
            if plugin_id.endswith(f"@{OLD}")
            for row in rows
            if row.get("scope") != "user"
        ]
        if scoped:
            raise MigrationError(
                "These are installed for one project, which this does not "
                "change: " + ", ".join(sorted(scoped))
            )
        offered = {plugin["name"] for plugin in manifest.get("plugins", [])}
        gone = sorted(set(self.plugins) - offered)
        if gone:
            raise MigrationError(
                f"No longer in the marketplace: {', '.join(gone)}. "
                "Uninstall them first."
            )

    def describe(self) -> None:
        """Print what a run would do."""
        source = " ".join(add_arguments(self.entry["source"]))
        print(_redact(f"{OLD} -> {NEW}, from {source}"))
        print(f"Plugins to move ({len(self.plugins)}): {', '.join(self.plugins)}")
        print("Saved data, options and the enabled state move with them.")
        if self.entry.get("autoUpdate"):
            print(AUTO_UPDATE_NOTE)


AUTO_UPDATE_NOTE = (
    "Auto-update does not carry over. Turn it on again in /plugin, Marketplaces."
)


# ---------- The steps ----------


def _add_local_copy(plan: Plan) -> None:
    """Register a local copy of the marketplace under the new name."""
    if plan.has_new:
        return
    home = state_dir()
    shutil.rmtree(plan.stage, ignore_errors=True)
    plan.stage.mkdir(parents=True)
    ignored = shutil.ignore_patterns(".venv", "node_modules", "__pycache__")
    for part in (".claude-plugin", "plugins"):
        shutil.copytree(
            plan.catalog / part, plan.stage / part, symlinks=True, ignore=ignored
        )
    (home / "source.json").write_text(json.dumps(plan.entry), encoding="utf-8")
    # Local scope declares it in this directory, not in the user's settings,
    # which would then refuse the real source.
    _claude("marketplace", "add", "--scope", "local", str(plan.stage), cwd=home)
    plan.staged = True


def _install(plan: Plan) -> list[str]:
    """Install each plugin under the new name and return any that failed."""
    present = _listed(NEW)
    failures = []
    for plugin in plan.plugins:
        # A dependency arrives with the plugin that needs it. Installing it
        # by name as well keeps ``claude plugin prune`` from removing it.
        if plugin in present and "errors" not in present[plugin]:
            continue
        try:
            _claude("install", *plan.options(plugin), f"{plugin}@{NEW}")
        except MigrationError as exc:
            failures.append(str(exc))
    return failures


def _match_enabled_state(plan: Plan) -> None:
    """Disable what was disabled.

    Claude Code refuses to disable a plugin that an enabled one needs. This
    repeats while a pass still disables something.
    """
    present = _listed(NEW)
    pending = [
        name
        for name, row in plan.plugins.items()
        if not row.get("enabled", True) and present.get(name, {}).get("enabled")
    ]
    while pending:
        refused = []
        for plugin in pending:
            try:
                _claude("disable", f"{plugin}@{NEW}")
            except MigrationError:
                refused.append(plugin)
        if len(refused) == len(pending):
            raise MigrationError(f"Could not disable {', '.join(refused)}.")
        pending = refused


def _retire(plan: Plan) -> None:
    """Remove each old plugin whose new install is proven."""
    present = _listed(NEW)
    unproven = []
    for plugin, row in plan.plugins.items():
        new = present.get(plugin)
        if (
            new is None
            or new.get("errors")
            or new.get("enabled") != row.get("enabled", True)
        ):
            unproven.append(plugin)
            continue
        _claude("uninstall", "--keep-data", f"{plugin}@{OLD}")
    if unproven:
        raise MigrationError(
            f"Still under {OLD}, because the new install could not be checked: "
            + ", ".join(unproven)
        )
    _claude("marketplace", "remove", OLD)


def _use_real_source(plan: Plan) -> None:
    """Point the new marketplace at its repository and drop the local copy."""
    if not plan.staged:
        return
    home = state_dir()
    shutil.rmtree(home / ".claude", ignore_errors=True)
    _claude("marketplace", "add", *add_arguments(plan.entry["source"]))
    if plan._is_stage(_plugins_file("known_marketplaces.json").get(NEW, {})):
        raise MigrationError(f"{NEW} still reads from {plan.stage}.")
    shutil.rmtree(plan.stage, ignore_errors=True)
    (home / "source.json").unlink()


def _back_up() -> None:
    """Keep Claude Code's own records as they were before the first run."""
    backup = state_dir() / "backup"
    if backup.exists():
        return
    backup.mkdir(parents=True)
    for path in (
        config_dir() / "settings.json",
        config_dir() / "plugins" / "known_marketplaces.json",
        config_dir() / "plugins" / "installed_plugins.json",
    ):
        if path.exists():
            shutil.copy2(path, backup / path.name)


def apply(plan: Plan) -> list[str]:
    """Carry out the plan and return notes for the user."""
    _back_up()
    notes = []
    if plan.registered:
        _add_local_copy(plan)
        notes = [note for plugin in plan.plugins if (note := share_data(plugin))]
        failures = _install(plan)
        # Before stopping for a failure, so that no disabled plugin is left on.
        try:
            _match_enabled_state(plan)
        except MigrationError as exc:
            failures.append(str(exc))
        if failures:
            raise MigrationError("\n".join(failures))
        _retire(plan)
    _use_real_source(plan)
    if plan.entry.get("autoUpdate"):
        notes.append(AUTO_UPDATE_NOTE)
    return notes


# ---------- Command line ----------


def _is_abandoned(lock: Path) -> bool:
    """Tell whether the run that took *lock* is gone."""
    if time.time() - lock.stat().st_mtime > STALE_LOCK_S:
        return True
    if os.name != "posix":
        return False  # signal 0 is not a harmless probe on Windows
    try:
        os.kill(int(lock.read_text(encoding="utf-8")), 0)
    except ProcessLookupError:
        return True
    except (ValueError, PermissionError):
        return False
    return False


@contextlib.contextmanager
def _only_run() -> Iterator[None]:
    """Hold a lock that keeps two sessions from moving one install at once."""
    lock = make_state_dir() / "lock"
    with contextlib.suppress(FileNotFoundError):
        if _is_abandoned(lock):
            lock.unlink()
    try:
        with lock.open("x", encoding="utf-8") as handle:
            handle.write(str(os.getpid()))
    except FileExistsError:
        raise MigrationError(
            f"Another run holds {lock}. Delete it if none is running."
        ) from None
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def _record(plugins: int, notes: list[str]) -> None:
    """Leave the result for the next session to report."""
    path = state_dir() / "outcome.json"
    path.write_text(json.dumps({"plugins": plugins, "notes": notes}), encoding="utf-8")


def migrate(carry_out: bool) -> None:
    """Print the plan, and carry it out when *carry_out* is set."""
    plan = Plan()
    if plan.finished:
        print(f"Nothing to migrate: {OLD} is not a configured marketplace.")
        return
    # Once the new name is registered, Claude Code will not update the old one.
    if carry_out and plan.registered and not plan.has_new:
        _claude("marketplace", "update", OLD)
        plan = Plan()
    plan.check()
    plan.describe()
    if not carry_out:
        print("Nothing was changed. Run again with --apply.")
        return
    with _only_run():
        try:
            notes = apply(plan)
        except (MigrationError, OSError) as exc:
            raise MigrationError(
                f"{exc}\nBoth names still work. Run this again to finish."
            ) from exc
        _record(len(_listed(NEW)), notes)
    for note in notes:
        print(note)
    print(f"Moved to {NEW}. Restart Claude Code.")


def main(argv: list[str] | None = None) -> int:
    """Run the command line. Returns 0, or 1 when the move did not finish."""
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
