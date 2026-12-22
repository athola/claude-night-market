"""Validate a plugin's structure: ``python -m sanctum.validators [PLUGIN_DIR]``.

Errors are what breaks loading: a file that is not UTF-8, unparseable
frontmatter, a missing name or description, a plugin.json path that points
at nothing. They exit 1. Warnings are conventions (a missing Usage section
or agent heading, no ``tools`` key) and are counted, then listed with
``--warnings``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ._results import PluginValidationResult
from .plugin import PluginValidator
from .sanctum import ComponentResult, iter_component_files, validate_component


def main(argv: list[str] | None = None) -> int:
    """Print every error, count warnings, and return 1 when any error exists."""
    parser = argparse.ArgumentParser(prog="python -m sanctum.validators")
    parser.add_argument("plugin_dir", nargs="?", default=".", type=Path)
    parser.add_argument("--warnings", action="store_true", help="list each warning")
    args = parser.parse_args(argv)

    root = args.plugin_dir
    findings: list[tuple[Path, ComponentResult | PluginValidationResult]] = [
        (
            root / ".claude-plugin" / "plugin.json",
            PluginValidator.validate_plugin_dir(root),
        )
    ]
    findings.extend(
        (component, validate_component(kind, component))
        for kind, component in iter_component_files(root)
    )

    errors = warnings = 0
    for source, result in findings:
        label = source.relative_to(root) if source.is_relative_to(root) else source
        for message in result.errors:
            print(f"error: {label}: {message}")
            errors += 1
        for message in result.warnings:
            if args.warnings:
                print(f"warning: {label}: {message}")
            warnings += 1

    print(f"{len(findings)} files checked: {errors} errors, {warnings} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
