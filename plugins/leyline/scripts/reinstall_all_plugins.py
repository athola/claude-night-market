#!/usr/bin/env python3
"""Reinstall all Claude Code plugins from their respective marketplaces.

This script reads the installed plugins configuration, uninstalls each plugin,
then reinstalls it. Useful for clearing cache corruption or version mismatches.
"""

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from update_all_plugins import read_installed_plugins


@dataclass(frozen=True)
class PhaseSpec:
    """Configuration for a single reinstall phase (uninstall or install)."""

    title: str
    action_label: str
    command: tuple[str, ...]
    timeout: int
    failure_label: str


# Plugins excluded from reinstall to prevent breaking the process
EXCLUDED_PLUGINS = {"hookify"}
SCRIPT_PREFIX = "reinstall-plugins-"
SCRIPT_SUFFIX = ".sh"
UNINSTALL_TIMEOUT = 30
INSTALL_TIMEOUT = 60


def _create_script_path() -> Path:
    """Create a secure temporary path for the reinstall script."""
    fd, path = tempfile.mkstemp(prefix=SCRIPT_PREFIX, suffix=SCRIPT_SUFFIX)
    os.close(fd)
    return Path(path)


def _option_arguments(plugin_id: str) -> list[str]:
    """Return ``--config`` arguments for a plugin's saved options.

    An uninstall deletes them, with ``--keep-data`` too. Claude Code keeps
    secrets elsewhere, and those have to be entered again.
    """
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    settings = config / "settings.json"
    if not settings.exists():
        return []
    configs = json.loads(settings.read_text(encoding="utf-8")).get("pluginConfigs", {})
    arguments = []
    for key, value in configs.get(plugin_id, {}).get("options", {}).items():
        text = value if isinstance(value, str) else json.dumps(value)
        arguments += ["--config", f"{key}={text}"]
    return arguments


def _run_plugin_command(
    command: list[str], timeout: int
) -> subprocess.CompletedProcess[str]:
    """Run a plugin command with timeout and captured output."""
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _execute_phase(
    spec: PhaseSpec,
    reinstallable: list[dict[str, Any]],
    options: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Execute a reinstall phase and return failures.

    *options* holds extra arguments by plugin id.
    """
    failed: list[dict[str, Any]] = []
    print(f"{spec.title}...")
    print("-" * 40)
    for plugin in reinstallable:
        print(f"  {spec.action_label} {plugin['name']}...", end=" ", flush=True)
        try:
            result = _run_plugin_command(
                [
                    "claude",
                    "plugin",
                    *spec.command,
                    *options.get(plugin["full_name"], []),
                    plugin["full_name"],
                ],
                timeout=spec.timeout,
            )
        except subprocess.TimeoutExpired:
            print("[TIMEOUT]")
            failed.append(plugin)
            continue
        except Exception as exc:
            print(f"[ERROR: {exc}]")
            failed.append(plugin)
            continue

        if result.returncode == 0:
            print("[OK]")
            continue

        print(f"[{spec.failure_label}]")
        if result.stderr:
            print(f"    Error: {result.stderr.strip()}")
        failed.append(plugin)

    return failed


def categorize_plugins(
    plugins: dict[str, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Categorize plugins into reinstallable and excluded."""
    reinstallable = []
    excluded = []

    for plugin_full_name, plugin_list in plugins.items():
        plugin_name = plugin_full_name.split("@")[0]
        marketplace = (
            plugin_full_name.split("@")[1] if "@" in plugin_full_name else "unknown"
        )

        for plugin_info in plugin_list:
            entry = {
                "full_name": plugin_full_name,
                "name": plugin_name,
                "marketplace": marketplace,
                "scope": plugin_info.get("scope", "user"),
                "version": plugin_info.get("version", "unknown"),
                "is_local": plugin_info.get("isLocal", False),
            }

            if plugin_name.lower() in EXCLUDED_PLUGINS:
                excluded.append(entry)
            else:
                reinstallable.append(entry)

    return reinstallable, excluded


def print_plugin_table(plugins: list[dict[str, Any]], title: str) -> None:
    """Print a formatted table of plugins."""
    if not plugins:
        return

    print(f"\n{title}")
    print("-" * 60)
    print(f"{'Plugin':<25} {'Marketplace':<25} {'Local':<6}")
    print("-" * 60)
    for p in plugins:
        local = "yes" if p["is_local"] else "no"
        print(f"{p['name']:<25} {p['marketplace']:<25} {local:<6}")


def generate_commands(
    reinstallable: list[dict[str, Any]], excluded: list[dict[str, Any]]
) -> None:
    """Generate copy-paste commands for manual execution."""
    print(f"\nFound {len(reinstallable) + len(excluded)} plugins")
    print(f"  - {len(reinstallable)} to reinstall")
    print(f"  - {len(excluded)} excluded (will not be touched)")

    if excluded:
        print("\n**Excluded plugins** (required for operation):")
        for p in excluded:
            print(f"  - {p['full_name']}")

    print_plugin_table(reinstallable, "Plugins to reinstall:")

    print("\n" + "=" * 60)
    print("UNINSTALL PHASE - Run these commands in order:")
    print("=" * 60)
    for p in reinstallable:
        print(f"/plugin uninstall {p['full_name']}")

    print("\n" + "=" * 60)
    print("INSTALL PHASE - Run these commands in order:")
    print("=" * 60)
    for p in reinstallable:
        print(f"/plugin install {p['full_name']}")

    print("\n" + "=" * 60)
    print("After completing all commands, restart Claude Code.")
    print("=" * 60)


def generate_script(
    reinstallable: list[dict[str, Any]], excluded: list[dict[str, Any]]
) -> None:
    """Generate a bash script for terminal execution."""
    script_path = _create_script_path()

    # Names come from installed_plugins.json; inside double quotes a `$(...)`
    # in one ran when the user executed the script.
    plugin_list = "\n".join(f"  {shlex.quote(p['full_name'])}" for p in reinstallable)
    excluded_note = ", ".join(p["name"] for p in excluded) if excluded else "none"
    excluded_note = excluded_note.replace("\n", " ")
    quoted_note = shlex.quote(f"(Excluded: {excluded_note})")

    install_lines = "\n".join(
        f"install {shlex.join([*_option_arguments(p['full_name']), p['full_name']])}"
        for p in reinstallable
    )

    script_content = f"""#!/bin/bash
# Generated reinstall script for Claude Code plugins
# Run from terminal: bash {script_path}
#
# Excluded plugins (not touched): {excluded_note}

set -e

PLUGINS=(
{plugin_list}
)

echo "Reinstalling ${{#PLUGINS[@]}} plugins..."
echo {quoted_note}
echo ""

echo "Phase 1: Uninstalling plugins..."
for plugin in "${{PLUGINS[@]}}"; do
  echo "  Uninstalling $plugin..."
  claude plugin uninstall --keep-data "$plugin" || \\
    echo "    ERROR: $plugin was not removed, so it will not be refreshed"
done

echo ""
echo "Phase 2: Installing plugins..."
install() {{
  echo "  Installing ${{!#}}..."
  claude plugin install "$@" || echo "    ERROR: Failed to install ${{!#}}"
}}
{install_lines}

echo ""
echo "Reinstall complete. Restart Claude Code to apply changes."
"""

    script_path.write_text(script_content)
    script_path.chmod(0o755)

    print(f"\nGenerated reinstall script: {script_path}")
    print(f"  - {len(reinstallable)} plugins to reinstall")
    print(f"  - {len(excluded)} excluded")
    print(f"\nRun with: bash {script_path}")


def execute_reinstall(
    reinstallable: list[dict[str, Any]], excluded: list[dict[str, Any]]
) -> None:
    """Execute the reinstall process directly."""
    print(f"\nReinstalling {len(reinstallable)} plugins...")
    if excluded:
        print(f"Excluded: {', '.join(p['name'] for p in excluded)}")
    print("")

    # Read before the uninstall, which deletes them.
    options = {p["full_name"]: _option_arguments(p["full_name"]) for p in reinstallable}
    failed_uninstall = _execute_phase(
        PhaseSpec(
            title="Phase 1: Uninstalling plugins",
            action_label="Uninstalling",
            # Without the flag, uninstall deletes the plugin's saved data.
            command=("uninstall", "--keep-data"),
            timeout=UNINSTALL_TIMEOUT,
            failure_label="WARN",
        ),
        reinstallable,
        {},
    )
    failed_install = _execute_phase(
        PhaseSpec(
            title="\nPhase 2: Installing plugins",
            action_label="Installing",
            command=("install",),
            timeout=INSTALL_TIMEOUT,
            failure_label="FAILED",
        ),
        reinstallable,
        options,
    )

    # Summary
    print("\n" + "=" * 50)
    print("REINSTALL SUMMARY")
    print("=" * 50)
    print(f"Total plugins: {len(reinstallable)}")
    print(f"Excluded: {len(excluded)}")
    print(f"Uninstall failures: {len(failed_uninstall)}")
    print(f"Install failures: {len(failed_install)}")

    if failed_install:
        print("\n[FAILED INSTALLS]:")
        for p in failed_install:
            print(f"  - {p['full_name']}")

    if failed_install:
        print(f"\n{len(failed_install)} plugin(s) failed to install.")
    if failed_uninstall:
        # Installing over an install succeeds and refreshes nothing.
        print(f"\n{len(failed_uninstall)} plugin(s) were not removed first, so")
        print("they were not refreshed. The errors are above.")
    if not failed_install and not failed_uninstall:
        print("\nAll plugins reinstalled successfully!")

    print("\nRestart Claude Code to apply changes.")

    if failed_install or failed_uninstall:
        sys.exit(1)


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Reinstall all Claude Code plugins",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--generate-script",
        action="store_true",
        help="Generate a bash script instead of executing directly",
    )
    parser.add_argument(
        "--list-only",
        action="store_true",
        help="Only list plugins and generate copy-paste commands",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without executing",
    )

    args = parser.parse_args()

    # Read and categorize plugins
    plugins = read_installed_plugins()
    if not plugins:
        print("[ERROR] No plugins found")
        sys.exit(1)

    reinstallable, excluded = categorize_plugins(plugins)

    if not reinstallable:
        print("[INFO] No plugins to reinstall (all excluded)")
        return

    # Execute based on mode
    if args.list_only:
        generate_commands(reinstallable, excluded)
    elif args.generate_script:
        generate_script(reinstallable, excluded)
    elif args.dry_run:
        print("[DRY RUN] Would reinstall the following plugins:\n")
        print_plugin_table(reinstallable, "Plugins to reinstall:")
        if excluded:
            print_plugin_table(excluded, "Excluded plugins:")
        print(f"\nTotal: {len(reinstallable)} plugins would be reinstalled")
    else:
        execute_reinstall(reinstallable, excluded)


if __name__ == "__main__":
    main()
