"""Test pattern recognition (pytest fixtures, test classes, lifecycle)."""

from __future__ import annotations

import ast
import re
from typing import Any

from ..async_analysis._base import parse_code

__all__ = ["TestPatternMixin"]


class TestPatternMixin:
    """Recognise testing patterns in code."""

    def recognize_test_patterns(
        self, code: str, _tree: ast.Module | None = None
    ) -> dict[str, Any]:
        """Recognize testing patterns in code.

        Args:
            code: Test code to analyze
            _tree: Pre-parsed AST (internal optimisation)

        Returns:
            Dictionary with recognized testing patterns
        """
        tree = _tree
        if code and tree is None:
            tree, _ = parse_code(code)
        recognized_patterns: list[str] = []
        pytest_patterns: list[str] = []
        structures: list[str] = []
        test_classes: list[str] = []
        lifecycle_methods: list[str] = []
        confidence = 0.0
        if code and tree is not None:
            # Detect pytest fixtures
            if "@pytest.fixture" in code or "@fixture" in code:
                pytest_patterns.append("fixture")
                recognized_patterns.append("test_pattern")
            structures, test_classes, lifecycle_methods = _test_class_patterns(tree)
            if test_classes:
                confidence = 0.9
            # Detect test functions
            if re.search(r"def test_\w+", code):
                recognized_patterns.append("test_pattern")
                confidence = max(confidence, 0.85)

        return {
            "recognized_patterns": recognized_patterns,
            "confidence": confidence,
            "patterns": {"pytest": pytest_patterns},
            "structures": structures,
            "test_classes": test_classes,
            "lifecycle_methods": lifecycle_methods,
        }


_LIFECYCLE_METHODS = frozenset(
    {
        "setup_method",
        "teardown_method",
        "setup_class",
        "teardown_class",
        "setUp",
        "tearDown",
    }
)


def _test_class_patterns(tree: ast.Module) -> tuple[list[str], list[str], list[str]]:
    """Return (structures, test class names, lifecycle methods) in a module.

    A class named ``Test*`` adds one ``test_class`` structure. Lifecycle
    methods are collected from every class, test-named or not.
    """
    structures: list[str] = []
    test_classes: list[str] = []
    lifecycle_methods: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            if node.name.startswith("Test"):
                structures.append("test_class")
                test_classes.append(node.name)
            lifecycle_methods.extend(
                item.name
                for item in node.body
                if isinstance(item, ast.FunctionDef) and item.name in _LIFECYCLE_METHODS
            )
    return structures, test_classes, lifecycle_methods
