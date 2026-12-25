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
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import IO, Any

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

OLD = "claude-night-market"
NEW = "night-market-flow"
COMMAND_TIMEOUT_S = 300
#: The renamed repository. A fork or a mirror kept its own name.
UPSTREAM = re.compile(rf"^(.*github\.com[:/])?athola/{OLD}(\.git)?/?$", re.IGNORECASE)

Json = dict[str, Any]


class MigrationError(Exception):
    """The migration cannot start, or could not finish."""


def config_dir() -> Path:
    """Return Claude Code's configuration directory."""
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def state_dir() -> Path:
    """Return where this keeps its lock, its staged copy and its outcome.

    One directory for each configuration directory: a person with a work and
    a personal profile has two installs to move.
    """
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    config = config_dir().resolve()
    if config == (Path.home() / ".claude").resolve():
        return base / NEW
    return base / f"{NEW}-{hashlib.sha256(str(config).encode()).hexdigest()[:12]}"


def make_state_dir() -> Path:
    """Create the state directory, readable by the user alone, and return it.

    It holds the marketplace URL and plugin options.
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


def write_json(path: Path, data: Json) -> None:
    """Write *data* so that a reader finds the old file or the whole new one."""
    part = path.with_name(f"{path.name}.part")
    part.write_text(json.dumps(data), encoding="utf-8")
    os.replace(part, path)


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
            encoding="utf-8",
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
    did not choose. Only the upstream repository was renamed, so any other
    address stays as it is.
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
    if pin and UPSTREAM.match(location):
        location = re.sub(OLD, NEW, location, flags=re.IGNORECASE)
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


def _note(plugin: str, text: str) -> None:
    """Print a note about a plugin's data, once, and keep it for the report.

    It is kept on disk because the run that writes it may not be the one
    that finishes.
    """
    path = state_dir() / "notes.txt"
    notes = path.read_text(encoding="utf-8") if path.exists() else ""
    if f"{plugin}: " in notes:
        return
    print(f"{plugin}: {text}")
    path.write_text(f"{notes}{plugin}: {text}\n", encoding="utf-8")


def _data_dirs(plugin: str) -> tuple[Path, Path]:
    data = config_dir() / "plugins" / "data"
    return data / f"{plugin}-{OLD}", data / f"{plugin}-{NEW}"


def share_data(plugin: str) -> None:
    """Give a plugin's data its new name and leave the old name as a link.

    Both names then reach the same files. A session that is still open loses
    nothing, and an uninstall under the old name removes only the link.
    Where links are not allowed, as on some Windows setups, the data stays
    under the old name until ``settle_data`` copies it.
    """
    old, new = _data_dirs(plugin)
    if old.is_symlink():
        if os.readlink(old) == new.name:
            return
        # A link the user made, to another disk or a synced folder, is
        # repeated under the new name.
        if new.is_dir() and not new.is_symlink() and _is_empty(new):
            new.rmdir()
        if not os.path.lexists(new):
            new.symlink_to(os.readlink(old), target_is_directory=True)
        return
    if old.is_dir() and new.is_dir():
        if not _is_empty(new) and not _is_empty(old):
            return
        (new if _is_empty(new) else old).rmdir()
    if old.is_dir():
        old.rename(new)
    new.mkdir(parents=True, exist_ok=True)
    try:
        old.symlink_to(new.name, target_is_directory=True)
    except FileExistsError:
        return  # an open session made the old directory again
    except OSError:
        if _is_empty(new):
            new.rmdir()
        else:
            new.rename(old)


def settle_data(plugin: str) -> None:
    """Deal with data that ``share_data`` could not put under both names.

    It runs just before the old plugin is removed, so that a copy has what
    the old plugin wrote until then.
    """
    old, new = _data_dirs(plugin)
    if old.is_symlink():
        target = os.readlink(old)
        if target != new.name and not (new.is_symlink() and os.readlink(new) == target):
            _note(plugin, f"both names hold data, in {target} and {new}")
        return
    if not old.is_dir() or _is_empty(old):
        return
    if new.is_dir() and not _is_empty(new):
        _note(plugin, f"both names hold data, so each was left as it is, in {old}")
        return
    # Under another name until it is whole: a directory with data in it is
    # left as it is.
    part = new.with_name(f"{new.name}.part")
    shutil.rmtree(part, ignore_errors=True)
    shutil.copytree(old, part, symlinks=True, ignore=_is_venv)
    if new.is_dir():
        new.rmdir()
    part.rename(new)
    _note(plugin, "data copied, because links are not allowed here")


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
        return bool(entry.get("source", {}).get("path") == str(self.stage))

    @property
    def finished(self) -> bool:
        """True when nothing is left under the old name or on the local copy."""
        return not self.registered and not self.staged

    @property
    def outdated(self) -> bool:
        """True when an update of the old marketplace would bring the new name."""
        source = self.entry.get("source", {})
        return bool(
            self.registered
            and not self.has_new
            and source.get("source") != "directory"
            and "ref" not in source
            and self._catalog_file().get("name") != NEW
        )

    def _catalog_file(self) -> Json:
        return read_json(self.catalog / ".claude-plugin" / "marketplace.json")

    @property
    def catalog(self) -> Path:
        """The checkout Claude Code keeps for the old marketplace."""
        return Path(self.entry["installLocation"])

    def options(self, plugin: str) -> list[str]:
        """Return ``--config`` arguments for a plugin's saved options.

        One that is already set under the new name is left alone. None of
        these is a secret. Claude Code keeps those elsewhere.
        """
        configs = read_json(config_dir() / "settings.json").get("pluginConfigs", {})
        saved = configs.get(f"{plugin}@{OLD}", {}).get("options", {})
        present = configs.get(f"{plugin}@{NEW}", {}).get("options", {})
        arguments = []
        for key, value in saved.items():
            if key in present:
                continue
            text = value if isinstance(value, str) else json.dumps(value)
            arguments += ["--config", f"{key}={text}"]
        return arguments

    def check(self) -> None:
        """Raise when the move cannot be completed, before anything changes."""
        if "source" not in self.entry:
            raise MigrationError(
                f"The source of {NEW} is not known. Run this, then try again: "
                f"claude plugin marketplace add athola/{NEW}"
            )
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
        manifest = self._catalog_file()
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
    write_json(home / "source.json", plan.entry)
    # Local scope declares it in this directory, not in the user's settings,
    # which would then refuse the real source.
    _claude("marketplace", "add", "--scope", "local", str(plan.stage), cwd=home)
    plan.staged = True


def _install(plan: Plan) -> list[str]:
    """Install each plugin under the new name and return any that failed.

    Each one by name, also when it is there already. A plugin that arrived
    as a dependency has none of the user's options yet, and ``claude plugin
    prune`` could remove it.
    """
    failures = []
    for plugin in plan.plugins:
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
        refused = {}
        for plugin in pending:
            try:
                _claude("disable", f"{plugin}@{NEW}")
            except MigrationError as exc:
                refused[plugin] = str(exc)
        if len(refused) == len(pending):
            raise MigrationError("\n".join(refused.values()))
        pending = list(refused)


def _retire(plan: Plan) -> None:
    """Remove each old plugin whose new install is proven."""
    present = _listed(NEW)
    unproven = []
    for plugin, row in plan.plugins.items():
        new = present.get(plugin, {"errors": ["not installed"]})
        errors = new.get("errors") or []
        if errors or new.get("enabled") != row.get("enabled", True):
            why = "; ".join(map(str, errors)) or "not in the same on/off state"
            unproven.append(f"{plugin} ({why})")
            continue
        settle_data(plugin)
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


def _back_up() -> None:
    """Keep what Claude Code recorded about plugins before the first run.

    From the settings it takes the plugin keys alone. Others, such as
    ``env``, can hold credentials.
    """
    backup = state_dir() / "backup"
    if backup.exists():
        return
    part = backup.with_name("backup.part")
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir()
    settings = read_json(config_dir() / "settings.json")
    kept = ("enabledPlugins", "pluginConfigs", "extraKnownMarketplaces")
    write_json(part / "settings.json", {k: settings[k] for k in kept if k in settings})
    for name in ("known_marketplaces.json", "installed_plugins.json"):
        write_json(part / name, _plugins_file(name))
    part.rename(backup)


def apply(plan: Plan) -> None:
    """Carry out the plan."""
    _back_up()
    if plan.registered:
        _add_local_copy(plan)
        for plugin in plan.plugins:
            share_data(plugin)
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


def _finish(entry: Json) -> list[str]:
    """Clean up, record the result for the next session, and return its notes."""
    home = state_dir()
    path = home / "notes.txt"
    notes = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    if entry.get("autoUpdate"):
        notes.append(AUTO_UPDATE_NOTE)
    write_json(home / "outcome.json", {"notes": notes})
    path.unlink(missing_ok=True)
    (home / "source.json").unlink(missing_ok=True)
    shutil.rmtree(home / "stage", ignore_errors=True)
    return notes


# ---------- Command line ----------


def _lock(handle: IO[str]) -> None:
    """Take the lock on an open file, or raise ``OSError``.

    The system releases it when the process ends, however it ends.
    """
    if sys.platform == "win32":
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextlib.contextmanager
def _only_run() -> Iterator[None]:
    """Hold a lock that keeps two sessions from moving one install at once."""
    with (make_state_dir() / "lock").open("a", encoding="utf-8") as handle:
        try:
            _lock(handle)
        except OSError:
            raise MigrationError("Another run is moving this install.") from None
        yield


def preview() -> None:
    """Print what a run would do, and change nothing."""
    plan = Plan()
    if plan.finished:
        print(f"Nothing to migrate: {OLD} is not a configured marketplace.")
        return
    if plan.outdated:
        print(f"Your copy of {OLD} may be from before the rename.")
        print("--apply updates it first, and stops if it still has the old name.")
    else:
        plan.check()
    plan.describe()
    print("Nothing was changed. Run again with --apply.")


def migrate() -> None:
    """Move the install, or finish a move that was cut short."""
    with _only_run():
        plan = Plan()
        if plan.finished:
            if plan.stage.is_dir():
                _finish(read_json(state_dir() / "source.json"))
            print(f"Nothing to migrate: {OLD} is not a configured marketplace.")
            return
        # Once the new name is registered, Claude Code will not update the
        # old one.
        if plan.registered and not plan.has_new:
            _claude("marketplace", "update", OLD)
            plan = Plan()
        plan.check()
        plan.describe()
        try:
            apply(plan)
        except (MigrationError, OSError) as exc:
            left = (
                "Both names still work."
                if OLD in _plugins_file("known_marketplaces.json")
                else "Your plugins work, from a local copy that gets no updates."
            )
            raise MigrationError(f"{exc}\n{left} Run this again to finish.") from exc
        for note in _finish(plan.entry):
            print(note)
        print(f"Moved to {NEW}. Restart Claude Code.")


def main(argv: list[str] | None = None) -> int:
    """Run the command line. Returns 0, or 1 when the move did not finish."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="carry out the plan")
    args = parser.parse_args(argv)
    try:
        migrate() if args.apply else preview()
    except MigrationError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
