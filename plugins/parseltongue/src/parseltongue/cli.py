"""Provide command-line interface for parseltongue."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

from parseltongue.analysis.async_analysis import (
    analyze_async_functions,
    analyze_concurrency_patterns,
    analyze_error_handling,
    analyze_resource_management,
    analyze_timeouts,
    detect_blocking_calls,
    detect_missing_await,
    detect_race_conditions,
)
from parseltongue.analysis.code_transformation import CodeTransformationSkill
from parseltongue.analysis.compatibility_checker import CompatibilityChecker
from parseltongue.analysis.pattern_matching import PatternMatchingSkill
from parseltongue.analysis.testing_guide import analyze_testing

_COMMANDS = (
    "analyze-async",
    "check-compat",
    "detect-patterns",
    "test-guide",
    "transform",
)


def _build_parser() -> argparse.ArgumentParser:
    """Build the parser for ``parseltongue <command> <path>`` and its options."""
    parser = argparse.ArgumentParser(
        prog="parseltongue",
        description="Parseltongue Python analysis tools",
    )
    parser.add_argument("command", choices=list(_COMMANDS))
    parser.add_argument("path", type=Path, help="File or directory to analyze")
    parser.add_argument(
        "--target-version",
        default="3.9",
        help="Target Python version (for compat check)",
    )

    parser.add_argument(
        "--test-path",
        type=Path,
        default=None,
        help="Test file to analyze alongside the source (test-guide only)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    if not argv:
        print("Parseltongue - Python Analysis Tools")
        print("Usage: parseltongue <command> <path>")
        print(f"Commands: {', '.join(_COMMANDS)}")
        return 0

    args = _build_parser().parse_args(argv)

    path: Path = args.path
    if not path.exists():
        print(f"Error: {path} does not exist", file=sys.stderr)
        return 1

    if not re.fullmatch(r"\d+(\.\d+)*", args.target_version):
        print(
            f"Error: invalid target version {args.target_version!r}; "
            "expected a dotted number such as 3.9",
            file=sys.stderr,
        )
        return 1

    test_code = (
        args.test_path.read_text(encoding="utf-8", errors="replace")
        if args.test_path
        else ""
    )

    single_file = path.is_file()
    sources = (
        {path.name: path.read_text(encoding="utf-8", errors="replace")}
        if single_file
        else _read_directory(path)
    )
    sources = {name: code for name, code in sources.items() if code}
    if not sources:
        print("No Python code found.", file=sys.stderr)
        return 1

    result = _analyze_sources(
        args.command, sources, single_file, args.target_version, test_code
    )
    print(json.dumps(result, indent=2, default=str))
    return 1 if "error" in result else 0


def _analyze_sources(
    command: str,
    sources: dict[str, str],
    single_file: bool,
    target_version: str,
    test_code: str,
) -> dict:
    """Run one command over the sources and return the printable report.

    A single file reports bare. A directory nests each file's report
    under ``files`` and adds a top-level ``error`` when any file failed.
    """
    if single_file:
        (code,) = sources.values()
        return _run_command(command, code, target_version, test_code)
    files = {
        name: _run_command(command, code, target_version, test_code)
        for name, code in sources.items()
    }
    result: dict = {"files": files}
    if any("error" in report for report in files.values()):
        result["error"] = "one or more files failed to analyze"
    return result


_SKIPPED_DIRECTORIES = frozenset(
    {"venv", "env", "node_modules", "site-packages", "__pycache__"}
)


def _read_directory(root: Path) -> dict[str, str]:
    """Read each .py file under root, skipping hidden and environment dirs."""
    sources: dict[str, str] = {}
    for py_file in sorted(root.rglob("*.py")):
        relative = py_file.relative_to(root)
        parents = relative.parts[:-1]
        if any(
            part.startswith(".") or part in _SKIPPED_DIRECTORIES for part in parents
        ):
            continue
        sources[relative.as_posix()] = py_file.read_text(
            encoding="utf-8", errors="replace"
        )
    return sources


_ASYNC_DETECTORS = (
    analyze_async_functions,
    detect_blocking_calls,
    detect_missing_await,
    analyze_error_handling,
    analyze_timeouts,
    analyze_resource_management,
    analyze_concurrency_patterns,
    detect_race_conditions,
)


async def _analyze_async(code: str) -> dict:
    """Merge every async detector's report; each owns one top-level key."""
    report: dict = {}
    for detector in _ASYNC_DETECTORS:
        report.update(await detector(code))
    return report


def _run_command(
    command: str, code: str, target_version: str, test_code: str = ""
) -> dict:
    if command == "analyze-async":
        return asyncio.run(_analyze_async(code))

    if command == "check-compat":
        return CompatibilityChecker().check_compatibility(code, [target_version])

    if command == "detect-patterns":
        return asyncio.run(PatternMatchingSkill().find_patterns(code))

    if command == "test-guide":
        return asyncio.run(analyze_testing(code, test_code))

    if command == "transform":
        return asyncio.run(CodeTransformationSkill().transform_code(code))

    return {"error": f"Unknown command: {command}"}


if __name__ == "__main__":
    sys.exit(main())
