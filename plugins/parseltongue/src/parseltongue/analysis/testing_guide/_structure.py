"""Test structure analysis mixin for TestingGuideSkill."""

from __future__ import annotations

import ast
import re
from typing import Any

from ..async_analysis._base import parse_code
from ._constants import MIN_FUNCTIONS_FOR_PARAMETRIZE

_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
# Assertion helpers that are not spelled ``assert*``: pytest.raises(),
# pytest.warns() and unittest's self.fail().
_ASSERTING_CALLS = frozenset({"raises", "warns", "fail"})
# Capitalized callables that are values or test doubles, not a class under
# test that a fixture should build.
_NON_FIXTURE_CONSTRUCTORS = frozenset(
    {"Path", "PurePath", "Mock", "MagicMock", "AsyncMock"}
)
_EXCEPTION_SUFFIXES = ("Error", "Exception", "Warning")


def _names_test(test_name: str, function_name: str) -> bool:
    """Return True when function_name is a whole underscore-run of test_name."""
    return bool(re.search(rf"(?:^|_){re.escape(function_name)}(?:_|$)", test_name))


class TestStructureMixin:
    """AST-based analysis of test structure and coverage."""

    async def analyze_testing(self, code: str, test_code: str = "") -> dict[str, Any]:
        # The helpers below drop a parse error, which read as "nothing to
        # recommend". Report it, as every other command does.
        for text in (code, test_code):
            if text:
                _, error = parse_code(text)
                if error:
                    return error
        recommendations: list[dict[str, Any]] = []
        findings: dict[str, Any] = {
            "source_analysis": {},
            "test_analysis": {},
        }

        # Analyze source code
        source_functions, source_classes = self._extract_source_elements(code)
        findings["source_analysis"] = {
            "public_functions": source_functions,
            "classes": source_classes,
        }

        # Analyze test code if provided
        if test_code:
            test_info = self._analyze_test_file(test_code)
            findings["test_analysis"] = test_info
            recommendations.extend(
                self._check_test_recommendations(test_info, source_functions, code)
            )
        elif source_functions:
            recommendations.append(
                {
                    "type": "no_tests",
                    "priority": "high",
                    "message": f"No test code provided. "
                    f"{len(source_functions)} public functions "
                    f"need tests.",
                }
            )

        return {"recommendations": recommendations, "findings": findings}

    def identify_anti_patterns(
        self, code: str, _tree: ast.Module | None = None
    ) -> dict[str, Any]:
        """Identify testing anti-patterns in test code.

        Args:
            code: Test code to analyze
            _tree: Pre-parsed AST (internal optimisation)

        Returns:
            Dictionary containing identified anti-patterns
        """
        anti_patterns: dict[str, Any] = {"recommendations": []}

        if not code:
            return {"anti_patterns": anti_patterns}

        tree = _tree
        if tree is None:
            tree, err = parse_code(code)
            if tree is None:
                return {"anti_patterns": anti_patterns, **(err or {})}

        self._check_direct_instantiation(tree, anti_patterns)
        self._check_private_method_testing(code, anti_patterns)
        self._check_assertions(tree, anti_patterns)

        return {"anti_patterns": anti_patterns}

    def _check_direct_instantiation(
        self, tree: ast.AST, anti_patterns: dict[str, Any]
    ) -> None:
        """Check for direct class instantiation without fixtures.

        Args:
            tree: AST tree to analyze
            anti_patterns: Dictionary to update with findings
        """
        for node in ast.walk(tree):
            if isinstance(node, _FUNCTION_NODES) and node.name.startswith("test_"):
                for child in ast.walk(node):
                    if (
                        isinstance(child, ast.Call)
                        and isinstance(child.func, ast.Name)
                        and child.func.id[0].isupper()
                        and child.func.id not in _NON_FIXTURE_CONSTRUCTORS
                        and not child.func.id.endswith(_EXCEPTION_SUFFIXES)
                        and "no_fixture_reuse" not in anti_patterns
                    ):
                        anti_patterns["no_fixture_reuse"] = {
                            "creates_new_instance": True,
                            "class_name": child.func.id,
                        }
                        anti_patterns["recommendations"].append(
                            "Use fixtures for shared setup"
                        )

    def _check_private_method_testing(
        self, code: str, anti_patterns: dict[str, Any]
    ) -> None:
        """Check for testing of private methods.

        Args:
            code: Code to analyze
            anti_patterns: Dictionary to update with findings
        """
        if re.search(r"\._\w+\(", code):
            anti_patterns["testing_private_methods"] = True
            anti_patterns["recommendations"].append(
                "Test public API instead of private methods"
            )

    def _check_assertions(self, tree: ast.AST, anti_patterns: dict[str, Any]) -> None:
        """Check for presence of assertions in test functions.

        Args:
            tree: AST tree to analyze
            anti_patterns: Dictionary to update with findings
        """
        for node in ast.walk(tree):
            if isinstance(node, _FUNCTION_NODES) and node.name.startswith("test_"):
                has_assert = any(
                    isinstance(child, ast.Assert)
                    or (
                        isinstance(child, ast.Call)
                        and isinstance(child.func, ast.Attribute)
                        and (
                            child.func.attr.startswith("assert")
                            or child.func.attr in _ASSERTING_CALLS
                        )
                    )
                    for child in ast.walk(node)
                )
                if not has_assert:
                    anti_patterns["no_assertions"] = True
                    anti_patterns["recommendations"].append(
                        "Add assertions to verify behavior"
                    )

    def _raised_exceptions(self, source_code: str) -> list[str]:
        """List exception class names raised in source, in first-seen order."""
        tree, _ = parse_code(source_code)
        if tree is None:
            return []
        raised: list[str] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Raise) or node.exc is None:
                continue
            target = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
            if isinstance(target, ast.Name) and target.id not in raised:
                raised.append(target.id)
        return raised

    def _extract_source_elements(
        self, code: str, _tree: ast.Module | None = None
    ) -> tuple[list[str], list[str]]:
        """Extract public functions and classes from source code.

        Args:
            code: Source code to analyze
            _tree: Pre-parsed AST (internal optimisation)

        Returns:
            Tuple of (functions list, classes list)
        """
        source_functions: list[str] = []
        source_classes: list[str] = []

        tree = _tree
        if tree is None:
            tree, _ = parse_code(code)
            if tree is None:
                return source_functions, source_classes

        for node in ast.walk(tree):
            if isinstance(node, _FUNCTION_NODES) and not node.name.startswith("_"):
                source_functions.append(node.name)
            if isinstance(node, ast.ClassDef):
                source_classes.append(node.name)

        return source_functions, source_classes

    def _check_test_recommendations(
        self,
        test_info: dict[str, Any],
        source_functions: list[str],
        code: str,
    ) -> list[dict[str, Any]]:
        """Generate test recommendations based on analysis.

        Args:
            test_info: Test file analysis results
            source_functions: List of public functions in source
            code: Source code to check for I/O operations

        Returns:
            List of recommendation dictionaries
        """
        recommendations: list[dict[str, Any]] = []

        # Find untested functions
        tested_names = set(test_info.get("tested_functions", []))
        for func in source_functions:
            if func not in tested_names and f"test_{func}" not in tested_names:
                has_test = any(_names_test(t, func) for t in tested_names)
                if not has_test:
                    recommendations.append(
                        {
                            "type": "missing_test",
                            "function": func,
                            "priority": "high",
                            "message": f"No test found for '{func}'",
                        }
                    )

        # Check assertion variety
        assertion_types = test_info.get("assertion_types", set())
        if len(assertion_types) <= 1:
            recommendations.append(
                {
                    "type": "assertion_variety",
                    "priority": "medium",
                    "message": "Low assertion variety.",
                }
            )

        # Check fixture usage
        if not test_info.get("uses_fixtures", False):
            recommendations.append(
                {
                    "type": "fixtures",
                    "priority": "medium",
                    "message": "No pytest fixtures detected.",
                }
            )

        # Check parametrize usage
        if (
            not test_info.get("uses_parametrize", False)
            and len(source_functions) > MIN_FUNCTIONS_FOR_PARAMETRIZE
        ):
            recommendations.append(
                {
                    "type": "parametrize",
                    "priority": "low",
                    "message": "Consider @pytest.mark.parametrize.",
                }
            )

        # Check mock usage for external dependencies
        if not test_info.get("uses_mocks", False):
            has_io = any(
                kw in code
                for kw in [
                    "open(",
                    "requests.",
                    "aiohttp",
                    "connect(",
                    "fetch",
                ]
            )
            if has_io:
                recommendations.append(
                    {
                        "type": "mocking",
                        "priority": "medium",
                        "message": "Source has I/O operations "
                        "but tests don't use mocks.",
                    }
                )

        return recommendations

    def _analyze_test_file(
        self, test_code: str, _tree: ast.Module | None = None
    ) -> dict[str, Any]:
        info: dict[str, Any] = {
            "tested_functions": [],
            "assertion_types": set(),
            "uses_fixtures": False,
            "uses_parametrize": False,
            "uses_mocks": False,
            "test_count": 0,
        }

        tree = _tree
        if tree is None:
            tree, _ = parse_code(test_code)
            if tree is None:
                return info

        for node in ast.walk(tree):
            if isinstance(node, _FUNCTION_NODES) and node.name.startswith("test_"):
                info["test_count"] += 1
                name = node.name.replace("test_", "", 1)
                info["tested_functions"].append(name)

                # Check for fixture params
                if node.args.args and len(node.args.args) > 1:
                    info["uses_fixtures"] = True

            # Check for decorators
            if isinstance(node, _FUNCTION_NODES):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Attribute) and dec.attr == "parametrize":
                        info["uses_parametrize"] = True
                    if isinstance(dec, ast.Name) and dec.id == "fixture":
                        info["uses_fixtures"] = True

        # Check assertions via regex
        for pattern, name in [
            (r"\bassert\b", "assert"),
            (r"assertEqual", "assertEqual"),
            (r"assertRaises", "assertRaises"),
            (r"assertIn", "assertIn"),
            (r"assertTrue", "assertTrue"),
            (r"assertFalse", "assertFalse"),
            (r"assertIsNone", "assertIsNone"),
            (r"pytest\.raises", "pytest.raises"),
        ]:
            if re.search(pattern, test_code):
                info["assertion_types"].add(name)

        # Check for mock usage
        if re.search(r"Mock\(|patch\(|MagicMock\(|AsyncMock\(", test_code):
            info["uses_mocks"] = True

        # Convert set to list for JSON serialization
        info["assertion_types"] = list(info["assertion_types"])

        return info
