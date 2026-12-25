#!/usr/bin/env python3
"""Update version strings across all version files in the repository.

Finds and updates:
- pyproject.toml, Cargo.toml, package.json (standard config files)
- plugin.json, metadata.json, marketplace.json (Claude Code plugins)
- openpackage.yml (OpenPackage manifests)

Excludes virtual environments and build directories by default.
"""

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from update_plugins_modules.constants import CACHE_EXCLUDES

# Directories holding scaffolding for projects this repo GENERATES. A version
# string inside one is the starting version of some future user project, not
# this repo's version, so bumping it is always wrong. Unlike CACHE_EXCLUDES,
# this is a correctness invariant: --include-cache must not reach past it.
SCAFFOLD_EXCLUDES: frozenset[str] = frozenset({"templates"})


_TOML_TABLE_HEADER = re.compile(r"^\s*\[+\s*([^\]]+?)\s*\]+\s*(?:#.*)?$")
# "" is the region before any header, where bare test fixtures keep the field.
_TOML_VERSION_TABLES = frozenset(
    {"", "package", "project", "tool.poetry", "workspace.package"}
)


# Manifests matched in any directory, and the ones matched only directly
# inside a .claude-plugin directory. __init__.py is matched everywhere and
# kept only when it declares __version__.
_ANY_DIR_MANIFESTS = frozenset(
    {
        "pyproject.toml",
        "Cargo.toml",
        "package.json",
        "openpackage.yml",
        "openclaw.plugin.json",
    }
)
_PLUGIN_MANIFESTS = _ANY_DIR_MANIFESTS | {
    "plugin.json",
    "metadata.json",
    "marketplace.json",
}


def find_version_files(root: Path, include_cache: bool = False) -> list[Path]:
    """Find all version files, excluding venvs and build dirs unless explicitly asked.

    Scaffolding templates are excluded unconditionally (see SCAFFOLD_EXCLUDES).

    Args:
        root: Root directory to search
        include_cache: If True, include cache/temp directories. Use with caution.

    Returns:
        Sorted list of paths to version files

    """
    skip = SCAFFOLD_EXCLUDES if include_cache else SCAFFOLD_EXCLUDES | CACHE_EXCLUDES
    version_files = []
    # One walk that prunes excluded directories: matching by pattern and
    # filtering afterwards walked every venv and node_modules eight times.
    # Only the parts below root are pruned, so a checkout under a directory
    # named build/ or worktrees/ still finds its files.
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        here = Path(dirpath)
        wanted = (
            _PLUGIN_MANIFESTS if here.name == ".claude-plugin" else _ANY_DIR_MANIFESTS
        )
        for name in filenames:
            if name not in wanted and name != "__init__.py":
                continue
            file = here / name
            # Only include __init__.py files that contain __version__
            if name == "__init__.py":
                try:
                    if "__version__" not in file.read_text(encoding="utf-8"):
                        continue
                except (OSError, UnicodeDecodeError) as exc:
                    print(
                        f"[update_versions] cannot read {file}: {exc}",
                        file=sys.stderr,
                    )
                    continue
            version_files.append(file)

    return sorted(version_files)


def update_version_field(
    content: str, field: str, new_version: str, *, json_style: bool = False
) -> str:
    """Replace a semver string for the given field name.

    Handles two common file formats:
    - TOML (json_style=False): ``field = "MAJOR.MINOR.PATCH"`` line-anchored
    - JSON  (json_style=True):  ``"field": "MAJOR.MINOR.PATCH"``
    """
    semver_pat = "[0-9]+\\.[0-9]+\\.[0-9]+"
    if json_style:
        pattern = rf'"{re.escape(field)}"\s*:\s*"{semver_pat}"'
        replacement = f'"{field}": "{new_version}"'
        return re.sub(pattern, replacement, content)
    pattern = re.compile(rf'^{re.escape(field)}\s*=\s*"{semver_pat}"')
    replacement = f'{field} = "{new_version}"'
    # Only the package's own table carries this repo's version. A
    # `version =` under [dependencies.x] or [tool.y] belongs to something else.
    section = ""
    lines = content.splitlines(keepends=True)
    for index, line in enumerate(lines):
        header = _TOML_TABLE_HEADER.match(line)
        if header:
            section = header.group(1).strip()
        elif section in _TOML_VERSION_TABLES:
            lines[index] = pattern.sub(replacement, line)
    return "".join(lines)


def update_pyproject_version(content: str, new_version: str) -> str:
    """Update version in TOML content (pyproject.toml, Cargo.toml, etc.)."""
    return update_version_field(content, "version", new_version)


def update_package_json_version(content: str, new_version: str) -> str:
    """Update version in JSON content (package.json, plugin.json, etc.)."""
    return update_version_field(content, "version", new_version, json_style=True)


def update_init_py_version(content: str, new_version: str) -> str:
    """Update __version__ in __init__.py content."""
    # Match: __version__ = "1.2.3"
    pattern = r'^__version__\s*=\s*"[0-9]+\.[0-9]+\.[0-9]+"'
    replacement = f'__version__ = "{new_version}"'
    return re.sub(pattern, replacement, content, flags=re.MULTILINE)


def update_openpackage_version(content: str, new_version: str) -> str:
    """Update version in openpackage.yml content."""
    # Match: version: 1.2.3 (YAML unquoted or quoted)
    pattern = r'^version:\s*["\']?[0-9]+\.[0-9]+\.[0-9]+["\']?'
    replacement = f"version: {new_version}"
    return re.sub(pattern, replacement, content, flags=re.MULTILINE)


_UPDATERS = {
    "pyproject.toml": update_pyproject_version,
    "Cargo.toml": update_pyproject_version,
    "package.json": update_package_json_version,
    "plugin.json": update_package_json_version,
    "openclaw.plugin.json": update_package_json_version,
    "metadata.json": update_package_json_version,
    "marketplace.json": update_package_json_version,
    "__init__.py": update_init_py_version,
    "openpackage.yml": update_openpackage_version,
}


def update_version_file(
    file_path: Path, new_version: str, dry_run: bool = True
) -> bool:
    """Update version in a single file.

    Raises:
        OSError, UnicodeDecodeError: the file could not be read or
            written. ``main`` reports it and exits nonzero, so a partial
            bump never reads as "no change".

    """
    content = file_path.read_text(encoding="utf-8")
    original = content

    updater = _UPDATERS.get(file_path.name)
    if updater is not None:
        content = updater(content, new_version)

    if content != original:
        if not dry_run:
            file_path.write_text(content, encoding="utf-8")
        return True
    return False


def _apply(
    version_files: list[Path], root: Path, new_version: str, dry_run: bool
) -> tuple[int, int]:
    """Update each file, printing its outcome; return (updated, failed)."""
    updated = 0
    failed = 0
    for file in version_files:
        try:
            changed = update_version_file(file, new_version, dry_run=dry_run)
        except (OSError, UnicodeDecodeError) as e:
            print(f"ERROR updating {file.relative_to(root)}: {e}", file=sys.stderr)
            failed += 1
            continue
        if changed:
            status = "[DRY RUN] Would update" if dry_run else "✓ Updated"
            print(f"  {status}: {file.relative_to(root)}")
            updated += 1
        else:
            print(f"  - No change: {file.relative_to(root)}")
    return updated, failed


def main():
    """Update version strings across all version files in the repository."""
    parser = argparse.ArgumentParser(
        description="Update versions across all version files",
        epilog=(
            "By default, cache/temp directories are excluded."
            " Use --include-cache to override."
        ),
    )
    parser.add_argument("version", help="New version (e.g., 1.2.5)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would change without modifying files",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="Repository root (default: current directory)",
    )
    parser.add_argument(
        "--include-cache",
        action="store_true",
        help=(
            "Include cache/temp directories (.venv, node_modules, etc.)."
            " Use with caution!"
        ),
    )

    args = parser.parse_args()

    # Validate version format
    if not re.match(r"^\d+\.\d+\.\d+$", args.version):
        print(
            f"ERROR: Invalid version format '{args.version}'."
            " Expected: MAJOR.MINOR.PATCH",
            file=sys.stderr,
        )
        return 1

    root = args.root.resolve()
    if not root.exists():
        print(f"ERROR: Root directory does not exist: {root}", file=sys.stderr)
        return 1

    if args.include_cache:
        print(
            "WARNING: Searching cache directories."
            " This may be slow and find unwanted files."
        )

    print(f"Searching for version files in: {root}")
    version_files = find_version_files(root, include_cache=args.include_cache)

    if not version_files:
        print("No version files found.")
        return 0

    print(f"\nFound {len(version_files)} version file(s):")
    for file in version_files:
        print(f"  - {file.relative_to(root)}")

    if args.dry_run:
        print("\n[DRY RUN] Would update to version:", args.version)
    else:
        print(f"\nUpdating to version: {args.version}")

    updated, failed = _apply(version_files, root, args.version, args.dry_run)

    print(
        f"\n{'Would update' if args.dry_run else 'Updated'}"
        f" {updated}/{len(version_files)} file(s)"
    )

    if failed:
        print(f"{failed} file(s) could not be updated.", file=sys.stderr)
        return 1

    if args.dry_run:
        print("\nRun without --dry-run to apply changes.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
