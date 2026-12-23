#!/usr/bin/env python3
"""Test Analysis Tool.

Analyzes codebase to identify test gaps, coverage issues, and areas needing
test updates. Part of the test-updates skill tooling suite.

Usage:
    python test_analyzer.py --scan /path/to/codebase
    python test_analyzer.py --coverage /path/to/tests
    python test_analyzer.py --changes /path/to/repo
"""

from __future__ import annotations

import argparse
import ast
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

_MIN_SPLIT_PARTS = 2


#: Directories whose Python is not this codebase's. A plugin root carries
#: its own .venv, and scanning it reported every vendored package as an
#: uncovered source file (23,697 of them across the repo).
_VENDORED_DIRS = frozenset(
    {".venv", ".uv-cache", ".uv-tools", "node_modules", "__pycache__", ".git"}
)


def _is_vendored(path: Path, root: Path) -> bool:
    """Return True when a segment below *root* is a vendored or cache directory.

    Segments above the root locate the codebase and say nothing about
    what it contains.
    """
    return any(part in _VENDORED_DIRS for part in path.relative_to(root).parts)


#: Files whose presence marks the root of a project. Test discovery walks
#: up to it, because the skill's own command scans src/ and the tests sit
#: beside src/, not under it.
_PROJECT_MARKERS = ("pyproject.toml", "setup.py", "setup.cfg", ".git")

_TEST_DIRS = frozenset({"test", "tests"})


def _project_root(path: Path) -> Path:
    """Return the nearest directory at or above *path* holding a project marker."""
    path = path.resolve()
    for directory in (path, *path.parents):
        if any((directory / marker).exists() for marker in _PROJECT_MARKERS):
            return directory
    return path


class TestAnalyzer:
    """Analyzes codebases for test coverage and gaps.

    ``coverage_percentage`` in a gap is a name match, not line coverage:
    the share of a file's public functions and classes whose name appears
    inside some test function's name in the matching test file. Use
    ``pytest --cov`` for coverage.
    """

    def __init__(self, codebase_path: Path) -> None:
        """Initialize the test analyzer."""
        self.codebase_path = Path(codebase_path)
        self.project_root = _project_root(self.codebase_path)
        self.test_patterns = ["test_*.py", "*_test.py"]
        self.source_patterns = ["*.py"]

    def _is_test_file(self, path: Path, root: Path) -> bool:
        """Whether *path* is a test module rather than a source module.

        A test_ prefix alone is not enough: scripts/test_analyzer.py is a
        tool, and was reported as the test file of nothing.
        """
        name = path.name
        if not (name.startswith("test_") or name.endswith("_test.py")):
            return False
        if any(part in _TEST_DIRS for part in path.relative_to(root).parts[:-1]):
            return True
        try:
            return "def test_" in path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False

    def _python_files(self, root: Path) -> list[Path]:
        return sorted(
            f
            for pattern in self.source_patterns
            for f in root.rglob(pattern)
            if not _is_vendored(f, root)
        )

    def scan_for_test_gaps(self) -> dict[str, Any]:
        """Scan codebase for files without corresponding tests.

        Source files come from the scanned directory. Test files come from
        the whole project, so scanning src/ still finds tests/.
        """
        root = self.codebase_path
        source_files = [
            f
            for f in self._python_files(root)
            if f.name not in {"__init__.py", "conftest.py"}
            and not self._is_test_file(f, root)
            and not any(part in _TEST_DIRS for part in f.relative_to(root).parts)
        ]
        project = self.project_root
        test_files = [
            f for f in self._python_files(project) if self._is_test_file(f, project)
        ]

        results: dict[str, Any] = {
            "source_files": source_files,
            "test_files": test_files,
            "uncovered_files": [],
            "coverage_gaps": [],
        }
        for source_file in source_files:
            gap_info = self._analyze_file_coverage(source_file, test_files)
            if gap_info["test_file"] is None:
                results["uncovered_files"].append(source_file)
            if gap_info["missing_tests"] or gap_info["coverage_percentage"] is None:
                results["coverage_gaps"].append(gap_info)
        return results

    def _analyze_file_coverage(
        self, source_file: Path, test_files: list[Path]
    ) -> dict[str, Any]:
        """Analyze coverage for a specific source file.

        ``coverage_percentage`` is None for a source file that cannot be
        parsed, since its public names are unknown.
        """
        test_file = self._find_test_file(source_file, test_files)
        try:
            source_tree = ast.parse(source_file.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError) as exc:
            return {
                "file": str(source_file),
                "missing_tests": [],
                "test_file": str(test_file) if test_file else None,
                "coverage_percentage": None,
                "reason": f"source not analyzed: {exc}",
            }

        names = [
            node.name
            for node in ast.walk(source_tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and not node.name.startswith("_")
        ]

        if not test_file:
            return {
                "file": str(source_file),
                "missing_tests": names,
                "test_file": None,
                "coverage_percentage": 0,
                "reason": "no test file found",
            }

        try:
            test_tree = ast.parse(test_file.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            return {
                "file": str(source_file),
                "missing_tests": names,
                "test_file": str(test_file),
                "coverage_percentage": 0,
                "reason": "test file does not parse",
            }

        test_names = [
            node.name[5:].lower()
            for node in ast.walk(test_tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")
        ]
        missing = [n for n in names if not any(n.lower() in t for t in test_names)]
        coverage_percentage = (
            (len(names) - len(missing)) / len(names) * 100 if names else 100
        )
        return {
            "file": str(source_file),
            "missing_tests": missing,
            "test_file": str(test_file),
            "coverage_percentage": coverage_percentage,
            "reason": (
                f"{len(missing)} of {len(names)} public names appear in no test name"
                if missing
                else "every public name appears in a test name"
            ),
        }

    def _find_test_file(self, source_file: Path, test_files: list[Path]) -> Path | None:
        """Find the test file for *source_file*, at any depth in the project.

        A test beside the source wins, then one under a tests/ directory,
        then any other match, so tests/unit/hooks/test_x.py is found.
        """
        wanted = {f"test_{source_file.stem}.py", f"{source_file.stem}_test.py"}
        matches = [f for f in test_files if f.name in wanted]
        if not matches:
            return None

        def rank(path: Path) -> tuple[int, str]:
            if path.parent == source_file.parent:
                return (0, str(path))
            if any(part in _TEST_DIRS for part in path.parts):
                return (1, str(path))
            return (2, str(path))

        return min(matches, key=rank)

    def analyze_git_changes(self) -> dict[str, Any]:
        """Analyze git changes to identify files needing test updates."""
        try:
            # Get changed files with status in a single call
            git_executable = shutil.which("git") or "git"
            # git binary validated
            result = subprocess.run(
                # quotepath=off: git C-quotes a non-ASCII path otherwise.
                [
                    git_executable,
                    "-c",
                    "core.quotepath=off",
                    "diff",
                    "--name-status",
                    "HEAD~1",
                ],
                check=False,
                capture_output=True,
                text=True,
                cwd=self.codebase_path,
            )

            if result.returncode != 0:
                return {"error": "Not a git repository or no history"}

            # Categorize changes by parsing status and filename together
            categories: dict[str, list[Path]] = {
                "modified": [],
                "added": [],
                "deleted": [],
                "renamed": [],
            }
            changed_files: list[Path] = []

            for line in result.stdout.strip().split("\n"):
                if not line.strip():
                    continue
                # A rename or copy line carries two tabs and two paths:
                # "R100\told.py\tnew.py". Splitting once left file_name as
                # "old.py\tnew.py", which still ends in ".py", so the filter
                # below passed it through and every downstream consumer saw
                # one path containing a tab. The new path is the one that
                # exists after the change, so it is the one to report.
                parts = [part.strip() for part in line.split("\t")]
                if len(parts) < _MIN_SPLIT_PARTS:
                    continue
                status = parts[0]
                file_name = parts[-1] if status[:1] in ("R", "C") else parts[1]
                if not file_name.endswith(".py"):
                    continue

                file_path = Path(file_name)
                changed_files.append(file_path)

                if status.startswith("M"):
                    categories["modified"].append(file_path)
                elif status.startswith("A"):
                    categories["added"].append(file_path)
                elif status.startswith("D"):
                    categories["deleted"].append(file_path)
                elif status.startswith("R"):
                    categories["renamed"].append(file_path)

            return {
                "changed_files": [str(f) for f in changed_files],
                "categories": {k: [str(f) for f in v] for k, v in categories.items()},
                "needs_tests": categories["added"] + categories["modified"],
            }

        except (OSError, subprocess.SubprocessError) as e:
            # Running git can fail on the environment. The parsing above
            # fails only on a bug, which should surface as a traceback.
            return {"error": str(e)}

    def generate_report(self, analysis_type: str = "coverage") -> str:
        """Generate analysis report."""
        if analysis_type == "coverage":
            results = self.scan_for_test_gaps()
        elif analysis_type == "changes":
            results = self.analyze_git_changes()
        else:
            return "Invalid analysis type. Use 'coverage' or 'changes'."

        return json.dumps(results, indent=2)


def _build_arg_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for the test analyzer."""
    parser = argparse.ArgumentParser(
        description="Analyze codebase for test coverage gaps and changes"
    )
    parser.add_argument("--scan", type=str, help="Scan directory for test gaps")
    parser.add_argument("--coverage", type=str, help="Analyze test coverage")
    parser.add_argument("--changes", type=str, help="Analyze git changes needing tests")
    parser.add_argument(
        "--report",
        choices=["coverage", "changes"],
        default="coverage",
        help="Report type to generate",
    )
    parser.add_argument(
        "--output-json",
        action="store_true",
        help="Output results as JSON for programmatic use",
    )
    return parser


def _run_analysis(target_path: str, args: argparse.Namespace) -> dict[str, Any]:
    """Run the requested analysis and return raw (non-serialized) results."""
    analyzer = TestAnalyzer(target_path)
    if args.changes:
        return analyzer.analyze_git_changes()
    return analyzer.scan_for_test_gaps()


def _print_uncovered_files(results: dict[str, Any]) -> None:
    """Print the uncovered-files section of the human-readable report."""
    if "uncovered_files" not in results:
        return
    max_display_files = 10
    uncovered = results["uncovered_files"]
    print(f"\nUncovered files ({len(uncovered)}):")
    for f in uncovered[:max_display_files]:
        print(f"  - {f}")
    if len(uncovered) > max_display_files:
        remaining = len(uncovered) - max_display_files
        print(f"  ... and {remaining} more")


def _print_coverage_gaps(results: dict[str, Any]) -> None:
    """Print the coverage-gaps section of the human-readable report."""
    if "coverage_gaps" not in results:
        return
    gaps = results["coverage_gaps"]
    print(f"\nCoverage gaps ({len(gaps)}):")
    for gap in gaps[:5]:
        print(f"  - {gap['file']}: {gap['reason']}")


def _print_human_report(
    target_path: str, args: argparse.Namespace, results: dict[str, Any]
) -> None:
    """Print the full human-readable analysis report."""
    print("=" * 60)
    print("Test Analysis Report")
    print("=" * 60)
    print(f"\nTarget: {target_path}")
    print(f"Report type: {args.report}")
    _print_uncovered_files(results)
    _print_coverage_gaps(results)
    print("\nFor full JSON output, use --output-json")


def _emit_results(
    target_path: str, args: argparse.Namespace, results: dict[str, Any]
) -> None:
    """Emit analysis results as JSON or a human-readable report."""
    if args.output_json:
        serializable_results = _make_serializable(results)
        output = {"success": True, "data": serializable_results}
        print(json.dumps(output, indent=2))
    else:
        _print_human_report(target_path, args, results)


def _handle_analysis_error(error: Exception, output_json: bool) -> None:
    """Report an analysis failure and exit with a non-zero status."""
    if output_json:
        print(json.dumps({"success": False, "error": str(error)}, indent=2))
    else:
        print(f"Error: {error}")
    raise SystemExit(1) from error


def main() -> None:
    """CLI entry point.

    Returns (JSON when --output-json):
        success (bool): Whether analysis completed
        data.source_files (list): Source files found
        data.test_files (list): Test files found
        data.uncovered_files (list): Files without tests
        data.coverage_gaps (list): Detailed coverage gap info
    """
    parser = _build_arg_parser()
    args = parser.parse_args()

    target_path = args.scan or args.coverage or args.changes
    if not target_path:
        parser.print_help()
        return

    try:
        results = _run_analysis(target_path, args)
        _emit_results(target_path, args, results)
    except Exception as e:
        _handle_analysis_error(e, args.output_json)


def _make_serializable(obj: Any) -> Any:
    """Convert objects to JSON-serializable format."""
    if isinstance(obj, dict):
        return {k: _make_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_make_serializable(item) for item in obj]
    elif isinstance(obj, Path):
        return str(obj)
    else:
        return obj


if __name__ == "__main__":
    main()
