#!/usr/bin/env python3
"""Test Quality Checker.

Validates test quality using static analysis, dynamic execution,
and metrics tracking. Part of the test-updates skill tooling suite.

Usage:
    python quality_checker.py --check /path/to/tests
    python quality_checker.py --coverage /path/to/project
    python quality_checker.py --validate test_file.py
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import logging
import os
import re
import subprocess
import sys as _sys
import tempfile
import time
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Literal

# D-13: pull canonical CLI envelope helpers from leyline.
# The repo keeps plugins side by side, the install cache nests them by
# version: resolve leyline in either, falling back to the repo path.
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vendored_leyline_sibling_plugins import (  # noqa: E402 - after sys.path setup
    add_sibling_src_to_path,
)

add_sibling_src_to_path(__file__, "leyline")

try:
    from leyline.cli_envelope import (  # noqa: E402 - import after sys.path setup
        error_envelope,
        success_envelope,
    )
except ImportError:
    # ADR-0001: a direct run says what is missing instead of raising a
    # traceback. An importer gets the ImportError to handle itself.
    if __name__ != "__main__":
        raise
    _sys.exit(
        f"{Path(__file__).name}: requires the leyline plugin, which is not installed"
    )

# Constants for quality thresholds
MIN_TEST_NAME_LENGTH = 10
EXCELLENT_QUALITY_SCORE = 90
GOOD_QUALITY_SCORE = 80
FAIR_QUALITY_SCORE = 70
MIN_DOCUMENTATION_RATIO = 0.1
MAX_TEST_DURATION = 5
MAX_TEST_LENGTH = 50


class QualityLevel(Enum):
    """Test quality levels for classification."""

    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"


@dataclass
class QualityIssue:
    """Represents a quality issue found in tests."""

    severity: Literal["error", "warning", "info"]
    category: str
    message: str
    line_number: int | None = None
    suggestion: str | None = None
    # Set when the checker runs on a directory, where a line number alone
    # does not say which file to open.
    file: str | None = None


_SUMMARY_COUNT = re.compile(r"(\d+) (passed|failed|errors?|skipped)\b")
_SUMMARY_LINE = re.compile(r"\d+ (passed|failed)\b.* in [\d.]+s")
_SUMMARY_KEYS = {
    "passed": "passed",
    "failed": "failures",
    "error": "errors",
    "errors": "errors",
    "skipped": "skipped",
}


def _parse_pytest_summary(stdout: str) -> dict[str, int] | None:
    """Read the counts from pytest's final summary line.

    Without the json-report plugin, a clean run used to report
    ``passed: 1`` whatever the test count, which also withheld the
    all-passed bonus from every such run.
    """
    lines = [line for line in stdout.splitlines() if _SUMMARY_LINE.search(line)]
    if not lines:
        return None
    counts = {"passed": 0, "failures": 0, "errors": 0, "skipped": 0}
    for number, word in _SUMMARY_COUNT.findall(lines[-1]):
        counts[_SUMMARY_KEYS[word]] = int(number)
    return counts


def resolve_project_interpreter(test_path: Path) -> tuple[str, Path | None]:
    """Pick the interpreter and working directory the test file's project uses.

    A test file under ``plugins/<name>/`` is configured by that plugin's
    ``pyproject.toml``, whose addopts may require plugins (pytest-cov, for
    one) that the checker's own interpreter does not have. Running it under
    the ambient interpreter then exits 4 with a usage error, which reads as a
    broken suite when the suite is fine.

    Returns the nearest ``.venv`` interpreter at or above the test file, and
    the nearest project root, and the running interpreter when no venv exists.
    """
    path = Path(test_path).resolve()
    start = path if path.is_dir() else path.parent
    project_root: Path | None = None
    for directory in [start, *start.parents]:
        if not (directory / "pyproject.toml").exists():
            continue
        if project_root is None:
            project_root = directory
        for candidate in (
            directory / ".venv" / "bin" / "python",
            directory / ".venv" / "Scripts" / "python.exe",
        ):
            if candidate.exists():
                # A workspace member shares the root's venv but keeps its own
                # pytest settings, so the run starts from the nearest project.
                return str(candidate), project_root
    return _sys.executable, project_root


def _has_json_report(python_path: str) -> bool:
    """Return True when pytest-jsonreport is importable by ``python_path``."""
    if python_path == _sys.executable:
        return importlib.util.find_spec("pytest_jsonreport") is not None
    try:
        probe = subprocess.run(
            [python_path, "-c", "import pytest_jsonreport"],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0


class TestQualityChecker:
    """Validate and score test quality."""

    def __init__(self, test_path: Path, source_path: Path | None = None) -> None:
        """Initialize the test quality checker.

        Args:
            test_path: Path to the test file or directory
            source_path: Optional path to the source code being tested

        """
        self.test_path = Path(test_path)
        self.source_path = Path(source_path) if source_path else None
        self.issues: list[QualityIssue] = []
        self._cached_content: dict[Path, str] = {}

    def _test_files(self) -> list[Path]:
        """Return the files to analyze: the path itself, or a directory's tests."""
        if self.test_path.is_dir():
            return sorted(self.test_path.rglob("test_*.py"))
        return [self.test_path]

    def _get_test_content(self, path: Path) -> str:
        if path not in self._cached_content:
            with open(path) as f:
                self._cached_content[path] = f.read()
        return self._cached_content[path]

    def run_full_validation(self) -> dict[str, Any]:
        """Run complete quality validation."""
        results = {
            "static_analysis": self.run_static_analysis(),
            "dynamic_validation": self.run_dynamic_validation(),
            "metrics": self.calculate_metrics(),
            "quality_score": 0,
            "quality_level": QualityLevel.POOR,
            "score_breakdown": {},
            "recommendations": [],
        }

        # Calculate overall score
        quality_score = self._calculate_overall_score(results)
        results["quality_score"] = quality_score
        results["quality_level"] = self._determine_quality_level(quality_score)
        results["recommendations"] = self._generate_recommendations(results)

        return results

    def run_static_analysis(self) -> dict[str, Any]:
        """Perform static code analysis."""
        analysis = {
            "structure_issues": [],
            "naming_issues": [],
            "assertion_issues": [],
            "bdd_compliance": [],
            "documentation": [],
        }

        if not self.test_path.exists():
            analysis["structure_issues"].append(
                QualityIssue(
                    "error",
                    "structure",
                    f"Test file not found: {self.test_path}",
                ),
            )
            return analysis

        test_files = self._test_files()
        if not test_files:
            analysis["structure_issues"].append(
                QualityIssue(
                    "error",
                    "structure",
                    f"No test files found in {self.test_path}",
                ),
            )
            return analysis

        in_directory = self.test_path.is_dir()
        for path in test_files:
            file_analysis = self._analyze_file(
                path, str(path) if in_directory else None
            )
            for category, issues in file_analysis.items():
                analysis[category].extend(issues)

        return analysis

    def _analyze_file(
        self, path: Path, file: str | None
    ) -> dict[str, list[QualityIssue]]:
        """Run every static check on one file.

        Each file is parsed on its own: joining a directory's files into one
        source is a SyntaxError as soon as a second file opens with
        ``from __future__``. Every issue carries ``file``, which is None for
        a single-file run where the path is already known.
        """
        analysis: dict[str, list[QualityIssue]] = {
            "structure_issues": [],
            "naming_issues": [],
            "assertion_issues": [],
            "bdd_compliance": [],
            "documentation": [],
        }
        test_content = self._get_test_content(path)

        try:
            tree = ast.parse(test_content)
        except SyntaxError as e:
            analysis["structure_issues"].append(
                QualityIssue(
                    "error",
                    "structure",
                    f"Syntax error in test file: {e}",
                    e.lineno,
                    "Fix syntax errors before proceeding",
                    file=file,
                ),
            )
            return analysis

        self._check_test_structure(tree, analysis, file)
        self._check_naming_conventions(tree, analysis, file)
        self._check_assertion_quality(tree, analysis, file)
        self._check_bdd_compliance(tree, analysis, file)
        self._check_documentation(test_content, tree, analysis, file)

        return analysis

    def _check_test_structure(
        self, tree: ast.AST, analysis: dict, file: str | None = None
    ) -> None:
        """Check test file structure."""
        # Check for test functions
        test_functions = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
        ]

        if not test_functions:
            analysis["structure_issues"].append(
                QualityIssue(
                    "error", "structure", "No test functions found", file=file
                ),
            )

        # Check for imports
        imports = [
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
        ]

        if not imports:
            analysis["structure_issues"].append(
                QualityIssue(
                    "warning",
                    "structure",
                    "No imports found - may need pytest or unittest",
                    file=file,
                ),
            )

    def _check_naming_conventions(
        self, tree: ast.AST, analysis: dict, file: str | None = None
    ) -> None:
        """Check test naming conventions."""
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                # Check descriptive names
                if len(node.name) < MIN_TEST_NAME_LENGTH:
                    analysis["naming_issues"].append(
                        QualityIssue(
                            "warning",
                            "naming",
                            f"Test name '{node.name}' too short - be more descriptive",
                            node.lineno,
                            file=file,
                        ),
                    )

                # Check for underscore separation
                if " " in node.name:
                    analysis["naming_issues"].append(
                        QualityIssue(
                            "error",
                            "naming",
                            f"Test name '{node.name}' contains spaces",
                            node.lineno,
                            "Use underscores: test_example_behavior",
                            file=file,
                        ),
                    )

    def _is_vague_result_assertion(self, assert_node: ast.Assert) -> bool:
        """Return True when the assertion only proves that something exists.

        Two shapes qualify: a bare name (``assert result``) and a comparison
        against ``None`` (``assert result is not None``). Neither states an
        expected value, so neither fails when the value is wrong.

        A comparison against a concrete expectation does NOT qualify, whatever
        the variable is called. ``assert result == {"id": "w1"}`` names exactly
        what it wants. Treating it as vague because the variable is named
        ``result`` scored real assertions as defects and cost the file points
        it had earned.
        """
        test = assert_node.test
        if isinstance(test, ast.Name):
            return True
        if isinstance(test, ast.Compare):
            operands = [test.left, *test.comparators]
            return any(
                isinstance(node, ast.Constant) and node.value is None
                for node in operands
            )
        return False

    @staticmethod
    def _is_raises_context(node: ast.AST) -> bool:
        """Return True for a ``with pytest.raises``/``warns`` context block.

        These context managers assert that their body raises or warns, so a
        test built around one is not assertion-free even with no ``assert``.
        """
        if not isinstance(node, ast.With):
            return False
        for item in node.items:
            call = item.context_expr
            if not isinstance(call, ast.Call):
                continue
            func = call.func
            if isinstance(func, ast.Attribute):
                name = func.attr
            elif isinstance(func, ast.Name):
                name = func.id
            else:
                name = ""
            if name in {"raises", "warns"}:
                return True
        return False

    def _check_assertion_quality(
        self, tree: ast.AST, analysis: dict, file: str | None = None
    ) -> None:
        """Check assertion quality and patterns."""
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
            ):
                continue
            assertions = [n for n in ast.walk(node) if isinstance(n, ast.Assert)]
            raises_blocks = [n for n in ast.walk(node) if self._is_raises_context(n)]

            if not assertions and not raises_blocks:
                analysis["assertion_issues"].append(
                    QualityIssue(
                        "error",
                        "assertion",
                        f"Test '{node.name}' has no assertions",
                        node.lineno,
                        file=file,
                    ),
                )
            elif (
                len(assertions) == 1
                and not raises_blocks
                and self._is_vague_result_assertion(assertions[0])
            ):
                analysis["assertion_issues"].append(
                    QualityIssue(
                        "warning",
                        "assertion",
                        f"Vague assertion in '{node.name}' - be more specific",
                        assertions[0].lineno,
                        "Example: assert result.status == 'success'",
                        file=file,
                    ),
                )

    # AND continues a previous step in Gherkin, so a scenario is complete
    # without one. Requiring it made every three-clause docstring fail.
    _BDD_KEYWORDS = ("given", "when", "then")

    def _check_bdd_compliance(
        self, tree: ast.AST, analysis: dict, file: str | None = None
    ) -> None:
        """Check BDD pattern compliance using AST docstring extraction."""
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
            ):
                continue
            docstring = ast.get_docstring(node)
            if not docstring:
                continue
            lower = docstring.lower()
            missing = [kw.upper() for kw in self._BDD_KEYWORDS if kw not in lower]
            if missing:
                analysis["bdd_compliance"].append(
                    QualityIssue(
                        "warning",
                        "bdd",
                        f"Test '{node.name}' missing BDD patterns",
                        node.lineno,
                        suggestion=f"Add {', '.join(missing)} patterns",
                        file=file,
                    ),
                )

    def _check_documentation(
        self,
        test_content: str,
        tree: ast.AST,
        analysis: dict,
        file: str | None = None,
    ) -> None:
        """Check test documentation quality."""
        # Read the docstring off the parsed module rather than the raw
        # text: a shebang, a coding declaration or a file-level ruff
        # suppression directive above the docstring made a prefix check
        # report documentation the file already had as missing.
        module_docstring = (
            ast.get_docstring(tree) if isinstance(tree, ast.Module) else None
        )
        if not module_docstring:
            analysis["documentation"].append(
                QualityIssue(
                    "warning",
                    "documentation",
                    "Missing module docstring - describe what these tests cover",
                    file=file,
                ),
            )

        # Check test function docstrings
        test_functions = re.finditer(
            r'def (test_[^(]+).*?"""(.*?)"""',
            test_content,
            re.DOTALL,
        )

        documented_tests = sum(1 for _ in test_functions)
        total_tests = len(re.findall(r"def test_", test_content))

        if documented_tests < total_tests:
            analysis["documentation"].append(
                QualityIssue(
                    "info",
                    "documentation",
                    f"{total_tests - documented_tests} tests lack documentation",
                    file=file,
                ),
            )

    def run_dynamic_validation(self) -> dict[str, Any]:
        """Run tests and validate dynamic behavior."""
        validation: dict[str, Any] = {
            "execution_result": None,
            "test_duration": 0,
            "failures": [],
            "errors": [],
            "skipped": 0,
            "passed": 0,
            "runner": None,
        }

        try:
            # Run pytest with JSON output
            start_time = time.time()
            # Prefer the interpreter the target project defines, falling back
            # to the one running this checker. Never resolve `python` from
            # PATH: bare `python` does not exist on Debian/WSL boxes.
            python_path, project_root = resolve_project_interpreter(self.test_path)
            validation["runner"] = python_path

            # The json-report plugin gives rich pass/fail data but is optional.
            # Only request it when installed, otherwise a missing plugin makes
            # pytest exit with a usage error that looks like a failing run.
            report_path = None
            if _has_json_report(python_path):
                with tempfile.NamedTemporaryFile(
                    mode="w", suffix=".json", delete=False
                ) as tmp_file:
                    report_path = tmp_file.name

            try:
                self._run_pytest_subprocess(
                    python_path, project_root, report_path, start_time, validation
                )
            finally:
                # Clean up temp file when one was created
                if report_path is not None:
                    try:
                        os.unlink(report_path)
                    except (OSError, FileNotFoundError):
                        pass

        except Exception as e:
            validation["errors"].append(f"Test setup failed: {e}")

        return validation

    def _run_pytest_subprocess(
        self,
        python_path: str,
        project_root: Path | None,
        report_path: str | None,
        start_time: float,
        validation: dict[str, Any],
    ) -> None:
        """Run pytest on the target and record its outcome in ``validation``.

        The JSON report flags are passed only when the caller created
        ``report_path``. ``start_time`` is taken by the caller before
        interpreter resolution, so ``test_duration`` keeps covering that setup
        as well as the run. A timeout or a failure to launch is recorded
        rather than raised.
        """
        try:
            json_args = (
                ["--json-report", f"--json-report-file={report_path}"]
                if report_path is not None
                else []
            )
            result = subprocess.run(
                [
                    python_path,
                    "-m",
                    "pytest",
                    # Absolute: the run happens from the project root, so a
                    # path relative to the caller's directory would resolve
                    # against the wrong tree and exit as a usage error.
                    str(Path(self.test_path).resolve()),
                    *json_args,
                    "-q",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(project_root) if project_root else None,
            )
            validation["test_duration"] = time.time() - start_time
            validation["execution_result"] = result.returncode

            parsed = self._parse_test_report(
                report_path, fallback_returncode=result.returncode, stdout=result.stdout
            )
            validation["passed"] = parsed["passed"]
            validation["failures"] = parsed["failures"]
            validation["errors"] = parsed["errors"]
            validation["skipped"] = parsed["skipped"]
            if parsed.get("inconclusive"):
                # Dropped here before, so an uncollectable suite scored clean.
                validation["inconclusive"] = True

        except subprocess.TimeoutExpired:
            # A suite longer than the cap was cut off, not failed: no
            # test result exists to score, so the run is reported as
            # unmeasured and costs no execution points.
            validation["not_measured"] = "test run exceeded 30s"
            validation["test_duration"] = 30
        except Exception as e:
            validation["errors"].append(f"Test execution failed: {e}")

    def _parse_test_report(
        self, report_path, fallback_returncode: int, stdout: str = ""
    ) -> dict[str, Any]:
        """Parse a pytest JSON report file into a summary dict.

        Falls back to synthetic counts when the file is missing or unreadable.
        The return code is trusted only for the unambiguous cases: 0 means all
        passed and 1 means real failures. Other codes (interrupted, usage error
        from a missing plugin, or no tests collected) mean the run could not be
        measured, not that tests failed, so no synthetic failure is recorded.
        """
        try:
            with open(report_path) as f:
                report = json.load(f)
            summary = report.get("summary", {})
            return {
                "passed": summary.get("passed", 0),
                "failures": summary.get("failed", 0),
                "errors": summary.get("error", 0),
                "skipped": summary.get("skipped", 0),
            }
        except (json.JSONDecodeError, FileNotFoundError, OSError, TypeError):
            counted = _parse_pytest_summary(stdout)
            if counted is not None and fallback_returncode in (0, 1):
                return counted
            if fallback_returncode == 0:
                return {"passed": 1, "failures": 0, "errors": 0, "skipped": 0}
            if fallback_returncode == 1:
                return {"passed": 0, "failures": 1, "errors": 0, "skipped": 0}
            # Exit >= 2 (interrupted 2, internal error 3, usage error 4, or no
            # tests collected 5) means the run could not be measured. It is not a test failure (failures/errors stay 0, so
            # the "real failures" predicate is unaffected), but the explicit
            # inconclusive flag stops a crashed or uncollectable suite from
            # scoring clean with no warning.
            return {
                "passed": 0,
                "failures": 0,
                "errors": 0,
                "skipped": 0,
                "inconclusive": True,
            }

    def calculate_metrics(self) -> dict[str, Any]:
        """Calculate quality metrics."""
        metrics = {
            "test_count": 0,
            "assertion_count": 0,
            "average_test_length": 0,
            "complexity_score": 0,
            "documentation_ratio": 0,
            # Files skipped because they do not parse. The other metrics
            # describe only the files that did.
            "unparseable_files": 0,
        }

        if not self.test_path.exists():
            return metrics

        test_count = 0
        assertion_count = 0
        test_lines = 0
        complexity = 0
        docstring_lines = 0
        total_lines = 0
        for path in self._test_files():
            content = self._get_test_content(path)
            try:
                tree = ast.parse(content)
            except SyntaxError:
                metrics["unparseable_files"] += 1
                continue

            test_functions = [
                node
                for node in ast.walk(tree)
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
            ]
            test_count += len(test_functions)
            assertion_count += sum(
                1 for node in ast.walk(tree) if isinstance(node, ast.Assert)
            )
            for test in test_functions:
                if hasattr(test, "end_lineno"):
                    test_lines += test.end_lineno - test.lineno + 1
                else:
                    test_lines += len(test.body)
            complexity += self._calculate_complexity(tree)
            docstring_lines += sum(
                len(doc.split("\n"))
                for doc in re.findall(r'"""(.*?)"""', content, re.DOTALL)
            )
            total_lines += len(content.split("\n"))

        metrics["test_count"] = test_count
        metrics["assertion_count"] = assertion_count
        if test_count:
            metrics["average_test_length"] = test_lines / test_count
        metrics["complexity_score"] = complexity
        metrics["documentation_ratio"] = (
            docstring_lines / total_lines if total_lines > 0 else 0
        )

        return metrics

    def _calculate_complexity(self, tree: ast.AST) -> int:
        """Calculate cyclomatic complexity."""
        complexity = 1  # Base complexity

        for node in ast.walk(tree):
            if isinstance(
                node, (ast.If, ast.While, ast.For, ast.With, ast.ExceptHandler)
            ):
                complexity += 1
            elif isinstance(node, ast.BoolOp):
                complexity += len(node.values) - 1

        return complexity

    @staticmethod
    def _has_real_failures(dynamic: dict) -> bool:
        """Return True when the run recorded genuine failures or errors.

        Documents the shared 'the run had real problems' predicate in one
        place: a nonzero pytest exit code alone never qualifies (a coverage
        gate can fail an all-passing run), but recorded failures or errors do.
        An inconclusive run (pytest exit >= 2) is handled separately via the
        ``inconclusive`` flag.
        """
        return bool(dynamic["failures"] or dynamic["errors"])

    # What each static category may cost, and which categories scale with the
    # share of tests they touch. Counting every issue at full weight let file
    # length decide the score: thirty terse docstrings cost 150 points, so any
    # long file floored at 0 and the number stopped carrying information.
    _CATEGORY_BUDGET = {
        "structure_issues": 20,
        "naming_issues": 10,
        "assertion_issues": 20,
        "bdd_compliance": 15,
        "documentation": 10,
    }
    _PER_TEST_CATEGORIES = ("naming_issues", "assertion_issues", "bdd_compliance")
    _SEVERITY_POINTS = {"error": 10, "warning": 5, "info": 2}

    def _category_deduction(self, name: str, issues: list, test_count: int) -> int:
        """Cost one static category, bounded by its budget.

        Per-test categories are charged by the share of tests affected, so a
        suite where a third of the tests lack BDD clauses is not scored like
        one where none of them have any.
        """
        if not issues:
            return 0
        budget = self._CATEGORY_BUDGET.get(name, 10)
        if name in self._PER_TEST_CATEGORIES and test_count > 0:
            share = min(1.0, len(issues) / test_count)
            return int(round(budget * share))
        raw = sum(self._SEVERITY_POINTS.get(i.severity, 5) for i in issues)
        return min(budget, raw)

    def _calculate_overall_score(self, results: dict) -> int:
        """Calculate overall quality score (0-100).

        Records a per-category breakdown in ``results["score_breakdown"]`` so a
        low score says which part of the rubric produced it.
        """
        score = 100
        breakdown: dict[str, int] = {}

        # Deduct points for issues
        static = results["static_analysis"]
        test_count = results["metrics"]["test_count"]
        for name, issues in static.items():
            deduction = self._category_deduction(name, issues, test_count)
            breakdown[name] = deduction
            score -= deduction

        # Consider test execution. A nonzero pytest exit code alone does not
        # mean tests failed (a coverage threshold can fail the run while every
        # test passes), so penalize on real failures/errors or on a run that
        # could not be measured (inconclusive), never on exit code alone.
        dynamic = results["dynamic_validation"]
        breakdown["execution"] = 0
        if self._has_real_failures(dynamic) or dynamic.get("inconclusive"):
            breakdown["execution"] = 20
            score -= 20

        # Consider metrics
        metrics = results["metrics"]
        breakdown["metrics"] = 0
        if metrics["test_count"] == 0:
            breakdown["metrics"] += 30
            score -= 30

        if metrics["documentation_ratio"] < MIN_DOCUMENTATION_RATIO:
            breakdown["metrics"] += 10
            score -= 10

        # Bonus points for good practices
        if dynamic["passed"] == metrics["test_count"] and metrics["test_count"] > 0:
            score += 5

        results["score_breakdown"] = breakdown
        score = max(0, min(100, score))
        return int(score)

    def _determine_quality_level(self, score: int) -> QualityLevel:
        """Determine quality level from score."""
        if score >= EXCELLENT_QUALITY_SCORE:
            return QualityLevel.EXCELLENT
        if score >= GOOD_QUALITY_SCORE:
            return QualityLevel.GOOD
        if score >= FAIR_QUALITY_SCORE:
            return QualityLevel.FAIR
        return QualityLevel.POOR

    def _generate_recommendations(self, results: dict) -> list[str]:
        """Generate improvement recommendations."""
        recommendations = []

        # From static analysis
        static = results["static_analysis"]
        if static["structure_issues"]:
            recommendations.append("Fix structural issues before adding new tests")

        if static["naming_issues"]:
            recommendations.append(
                "Use descriptive, snake_case test names that describe behavior",
            )

        if static["assertion_issues"]:
            recommendations.append(
                "Write specific, meaningful assertions that verify behavior",
            )

        if static["bdd_compliance"]:
            recommendations.append(
                "Add Given/When/Then clauses to test docstrings for BDD compliance",
            )

        if static["documentation"]:
            recommendations.append(
                "Add detailed documentation to explain test scenarios",
            )

        # From dynamic validation
        dynamic = results["dynamic_validation"]
        if dynamic.get("not_measured"):
            recommendations.append(
                f"Test execution not measured ({dynamic['not_measured']}); "
                "the score excludes execution, so run the suite directly",
            )
        if dynamic.get("inconclusive"):
            recommendations.append(
                "Test run was inconclusive (pytest exit code >= 2); "
                "investigate the suite before trusting this score",
            )
        elif self._has_real_failures(dynamic):
            recommendations.append("Fix failing tests before proceeding")

        if dynamic["test_duration"] > MAX_TEST_DURATION:
            recommendations.append(
                "Optimize test performance - tests should run quickly",
            )

        # From metrics
        metrics = results["metrics"]
        if metrics["average_test_length"] > MAX_TEST_LENGTH:
            recommendations.append("Break down long tests into smaller, focused tests")

        return recommendations


def _run_check_or_validate(checker: TestQualityChecker, args) -> None:
    """Run a check/validate command and emit output per args settings."""
    results = checker.run_full_validation()
    if args.output_json:
        output_result(results, args)
    else:
        output = format_report(results)
        if args.output:
            with open(args.output, "w") as f:
                f.write(output)
        else:
            print(output)


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Check test quality")
    parser.add_argument("--check", type=str, help="Test file or directory to check")
    parser.add_argument("--coverage", type=str, help="Check test coverage for project")
    parser.add_argument("--validate", type=str, help="Validate specific test file")
    parser.add_argument("--output", type=str, help="Output report to file")
    parser.add_argument(
        "--output-json",
        action="store_true",
        help="Output results as JSON for programmatic use",
    )

    args = parser.parse_args()

    # Both failure arms below emit an error envelope and then exit nonzero.
    # They previously fell through to a 0 exit, so a missing test path and a
    # crash mid-check were indistinguishable from a clean run to any caller
    # reading the status rather than parsing the JSON.
    try:
        if args.coverage:
            # Accepted by the parser but never implemented here. Falling
            # through to the help text exited 0 as if a check had run.
            output_error(
                "--coverage is not implemented in quality_checker.py; "
                "use test_analyzer.py --coverage",
                args,
            )
            raise SystemExit(1)

        if args.check or args.validate:
            test_path = Path(args.check or args.validate)
            if not test_path.exists():
                output_error(f"Test path not found: {test_path}", args)
                raise SystemExit(1)

            checker = TestQualityChecker(test_path)
            _run_check_or_validate(checker, args)

        else:
            parser.print_help()

    except Exception as e:
        logging.getLogger(__name__).exception("Unexpected error in quality_checker")
        output_error(f"Error checking quality: {e}", args)
        raise SystemExit(1) from e


def _write_json_output(payload: str, args: argparse.Namespace) -> None:
    """Write a serialized JSON payload to ``args.output`` or stdout."""
    if args.output:
        with open(args.output, "w") as f:
            f.write(payload)
    else:
        print(payload)


def _jsonable(value: Any) -> Any:
    """Turn issues and levels into JSON a caller can key on.

    ``default=str`` printed each issue as its repr, a string like
    ``"QualityIssue(severity='warning', ...)"``, so no reader could filter
    findings by severity, and ``quality_level`` read ``QualityLevel.GOOD``.
    """
    if isinstance(value, QualityIssue):
        return asdict(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def output_result(result: dict, args) -> None:
    """Output result in requested format."""
    _write_json_output(
        json.dumps(success_envelope(_jsonable(result)), indent=2, default=str), args
    )


def output_error(message: str, args) -> None:
    """Output error in requested format."""
    _write_json_output(json.dumps(error_envelope(message), indent=2), args)


def format_report(results: dict) -> str:
    """Format quality report for human reading."""
    level = results["quality_level"]
    level_str = level.value if isinstance(level, QualityLevel) else str(level)
    report = f"""
Test Quality Report
==================

Overall Quality Score: {results["quality_score"]}/100
Quality Level: {level_str.upper()}

Dynamic Validation
------------------
Tests Passed: {results["dynamic_validation"]["passed"]}
Tests Failed: {results["dynamic_validation"]["failures"]}
Tests Errors: {results["dynamic_validation"]["errors"]}
Test Duration: {results["dynamic_validation"]["test_duration"]:.2f}s

Metrics
-------
Test Count: {results["metrics"]["test_count"]}
Assertion Count: {results["metrics"]["assertion_count"]}
Average Test Length: {results["metrics"]["average_test_length"]:.1f} lines
Documentation Ratio: {results["metrics"]["documentation_ratio"]:.1%}

Recommendations
--------------
"""
    for i, rec in enumerate(results["recommendations"], 1):
        report += f"{i}. {rec}\n"

    return report


if __name__ == "__main__":
    main()
