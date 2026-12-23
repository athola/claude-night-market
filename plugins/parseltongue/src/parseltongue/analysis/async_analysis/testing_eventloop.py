"""Async testing patterns and event loop usage analysis."""

from __future__ import annotations

import ast
import asyncio
from typing import Any

from ._base import is_call_to, parse_code
from .error_timeout import analyze_error_handling
from .resource_performance import analyze_resource_management

__all__ = [
    "analyze_event_loop_usage",
    "analyze_testing_patterns",
    "validate_best_practices",
]


async def analyze_testing_patterns(
    code: str, _tree: ast.Module | None = None
) -> dict[str, Any]:
    """Analyze async testing patterns.

    Args:
        code: Python code to analyze
        _tree: Pre-parsed AST (internal optimisation)

    Returns:
        Dictionary containing testing pattern analysis

    """
    if not code:
        return {"testing_analysis": {}}

    tree, err = parse_code(code, _tree)
    if tree is None:
        return {"testing_analysis": {}, **(err or {})}

    uses_pytest_asyncio, async_test_count, uses_asyncmock = _async_test_usage(tree)
    timeout_testing = "TimeoutError" in code or "wait_for" in code
    concurrency_testing = "asyncio.gather" in code or "create_task" in code

    return {
        "testing_analysis": {
            "uses_pytest_asyncio": uses_pytest_asyncio,
            "async_test_count": async_test_count,
            "mocking_patterns": {
                "uses_asyncmock": uses_asyncmock,
            },
            "timeout_testing": timeout_testing,
            "concurrency_testing": concurrency_testing,
        }
    }


def _async_test_usage(tree: ast.Module) -> tuple[bool, int, bool]:
    """Return (uses pytest-asyncio, async test count, uses AsyncMock).

    pytest-asyncio counts when any async function carries an
    ``@<x>.asyncio`` decorator.
    """
    uses_pytest_asyncio = False
    async_test_count = 0
    uses_asyncmock = False
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef):
            if node.name.startswith("test_"):
                async_test_count += 1
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Attribute) and decorator.attr == "asyncio":
                    uses_pytest_asyncio = True
        if isinstance(node, ast.Call) and is_call_to(node, "AsyncMock"):
            uses_asyncmock = True
    return uses_pytest_asyncio, async_test_count, uses_asyncmock


def _is_loop_close(call: ast.Call) -> bool:
    """Match ``<loop>.close()`` where the receiver is named like a loop or is a
    ``get_event_loop()``-style call. A file handle's close() does not count.
    """
    func = call.func
    if not (isinstance(func, ast.Attribute) and func.attr == "close"):
        return False
    receiver = func.value
    if isinstance(receiver, ast.Name):
        return "loop" in receiver.id.lower()
    if isinstance(receiver, ast.Attribute):
        return "loop" in receiver.attr.lower()
    return isinstance(receiver, ast.Call) and any(
        is_call_to(receiver, name)
        for name in ("get_event_loop", "new_event_loop", "get_running_loop")
    )


async def analyze_event_loop_usage(code: str) -> dict[str, Any]:
    """Analyze event loop usage patterns in async code.

    Args:
        code: Python code to analyze

    Returns:
        Dictionary containing event loop analysis

    """
    if not code:
        return {"event_loop_analysis": {}}

    loop_management: dict[str, int] = {
        "get_event_loop_usage": 0,
        "new_event_loop_usage": 0,
        "get_running_loop_usage": 0,
    }
    callback_usage: list[str] = []
    proper_loop_close = False

    if "get_event_loop" in code:
        loop_management["get_event_loop_usage"] = code.count("get_event_loop")
    if "new_event_loop" in code:
        loop_management["new_event_loop_usage"] = code.count("new_event_loop")
    if "get_running_loop" in code:
        loop_management["get_running_loop_usage"] = code.count("get_running_loop")

    for pattern in ["call_soon", "call_later", "call_at"]:
        if pattern in code:
            callback_usage.append(pattern)

    tree, _ = parse_code(code)
    if tree is not None:
        proper_loop_close = any(
            isinstance(node, ast.Call) and _is_loop_close(node)
            for node in ast.walk(tree)
        )

    return {
        "event_loop_analysis": {
            "loop_management": loop_management,
            "callback_usage": callback_usage,
            "cleanup_patterns": {
                "proper_loop_close": proper_loop_close,
            },
        }
    }


def _best_practice_checks(
    code: str, error_result: dict[str, Any], resource_result: dict[str, Any]
) -> tuple[tuple[str, bool, str], ...]:
    """Return (practice, followed, recommendation if not) for each of four checks.

    Checks async context managers, try/except, resource cleanup and
    concurrent processing, in that order.
    """
    services = resource_result["resource_management"].get("services", {})
    return (
        (
            "context_manager_usage",
            "__aenter__" in code or "async with" in code,
            "Use async context managers for resources",
        ),
        (
            "error_handling",
            bool(error_result["error_handling"].get("try_catch_blocks")),
            "Add try/except blocks for error handling",
        ),
        (
            "resource_cleanup",
            any(s.get("closes_session", False) for s in services.values())
            or "__aexit__" in code,
            "Ensure resources are properly cleaned up",
        ),
        (
            "concurrent_processing",
            "asyncio.gather" in code or "create_task" in code,
            "Consider concurrent processing with asyncio.gather",
        ),
    )


async def validate_best_practices(code: str) -> dict[str, Any]:
    """Validate async code against best practices.

    Args:
        code: Python code to analyze

    Returns:
        Dictionary containing validation results

    """
    if not code:
        return {"validation": {"good_practices": {}, "compliance_score": 0.0}}

    tree, err = parse_code(code)
    if tree is None:
        return {
            "validation": {
                "good_practices": {},
                "compliance_score": 0.0,
                **(err or {}),
            }
        }

    error_result, resource_result = await asyncio.gather(
        analyze_error_handling(code, _tree=tree),
        analyze_resource_management(code, _tree=tree),
    )
    checks = _best_practice_checks(code, error_result, resource_result)
    good_practices: dict[str, bool] = {}
    recommendations: list[str] = []
    score = 0.0
    total_checks = len(checks)
    for practice, passed, recommendation in checks:
        if passed:
            good_practices[practice] = True
            score += 1
        else:
            recommendations.append(recommendation)

    compliance_score = score / total_checks if total_checks > 0 else 0.0

    return {
        "validation": {
            "good_practices": good_practices,
            "compliance_score": compliance_score,
            "recommendations": recommendations,
        }
    }
