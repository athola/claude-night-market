"""Blocking call and missing await detection in async code."""

from __future__ import annotations

import ast
from typing import Any

from ._base import is_call_to, parse_code

__all__ = ["detect_blocking_calls", "detect_missing_await"]


def _bare_sleep_is_asyncio(tree: ast.Module) -> bool:
    """Whether a bare ``sleep`` name comes from ``from asyncio import sleep``."""
    return any(
        isinstance(node, ast.ImportFrom)
        and node.module == "asyncio"
        and any(
            alias.name == "sleep" and alias.asname in (None, "sleep")
            for alias in node.names
        )
        for node in ast.walk(tree)
    )


def _is_blocking_sleep(call: ast.Call, bare_sleep_blocks: bool) -> bool:
    """Match time.sleep() and a bare sleep() not imported from asyncio."""
    return is_call_to(call, "time.sleep") or (
        bare_sleep_blocks
        and isinstance(call.func, ast.Name)
        and call.func.id == "sleep"
    )


def _collect_sync_function_info(
    tree: ast.Module,
    sync_func_blocking: dict[str, list[str]],
    bare_sleep_blocks: bool,
) -> None:
    """Collect information about sync functions and their blocking calls."""
    for node in ast.walk(tree):
        # AsyncFunctionDef is not a FunctionDef subclass.
        if isinstance(node, ast.FunctionDef):
            for child in ast.walk(node):
                if not isinstance(child, ast.Call):
                    continue
                if _is_blocking_sleep(child, bare_sleep_blocks):
                    sync_func_blocking.setdefault(node.name, []).append("time_sleep")
                elif is_call_to(child, "requests.get") or is_call_to(
                    child, "requests.post"
                ):
                    sync_func_blocking.setdefault(node.name, []).append("requests")
                elif isinstance(child.func, ast.Name) and child.func.id == "open":
                    sync_func_blocking.setdefault(node.name, []).append("file_io")


_BLOCKING_ADVICE = {
    "time_sleep": "Replace time.sleep() with asyncio.sleep()",
    "requests": "Replace requests with aiohttp",
    "file_io": "Consider using aiofiles for async file I/O",
}


def _loop_body_nodes(func: ast.AsyncFunctionDef) -> list[ast.AST]:
    """Nodes of an async body that run on the event loop.

    A nested function or lambda runs only when something calls it, which
    is often a worker thread through run_in_executor; a call to it from
    this body is checked as a sync function call instead.
    """
    nodes: list[ast.AST] = []
    stack: list[ast.AST] = list(func.body)
    while stack:
        node = stack.pop()
        nodes.append(node)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        stack.extend(ast.iter_child_nodes(node))
    return nodes


def _check_time_sleep(
    call: ast.Call,
    blocking_patterns: dict[str, Any],
    recommendations: list[str],
    bare_sleep_blocks: bool,
) -> None:
    """Check for time.sleep() calls."""
    if _is_blocking_sleep(call, bare_sleep_blocks):
        blocking_patterns["time_sleep"] = {"blocks_event_loop": True}
        recommendations.append("Replace time.sleep() with asyncio.sleep()")


def _check_requests(
    call: ast.Call,
    blocking_patterns: dict[str, Any],
    recommendations: list[str],
) -> None:
    """Check for requests library calls."""
    if is_call_to(call, "requests.get") or is_call_to(call, "requests.post"):
        blocking_patterns["requests"] = {"blocks_event_loop": True}
        recommendations.append("Replace requests with aiohttp")


def _check_file_io(
    call: ast.Call,
    blocking_patterns: dict[str, Any],
    recommendations: list[str],
) -> None:
    """Check for file I/O blocking calls."""
    if isinstance(call.func, ast.Name) and call.func.id == "open":
        blocking_patterns["file_io"] = {"blocks_event_loop": True}
        recommendations.append("Consider using aiofiles for async file I/O")


def _check_sync_function_call(
    call: ast.Call,
    sync_func_blocking: dict[str, list[str]],
    blocking_patterns: dict[str, Any],
    recommendations: list[str],
) -> None:
    """Check for calls to sync functions from async context."""
    # A direct call, or one through `self`/`cls`, names a function in this
    # file. `client.close()` is a method of whatever `client` is, not the
    # file's own `def close()`.
    func = call.func
    call_name = None
    if isinstance(func, ast.Name):
        call_name = func.id
    elif (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id in ("self", "cls")
    ):
        call_name = func.attr

    # A helper that does no blocking I/O does not block the loop.
    if call_name and call_name in sync_func_blocking:
        blocking_patterns["sync_function_call"] = {
            "function_name": call_name,
            "blocks_event_loop": True,
        }
        recommendations.append(f"Consider making '{call_name}' async")
        for blocking in sync_func_blocking[call_name]:
            blocking_patterns[blocking] = {"blocks_event_loop": True}
            recommendations.append(_BLOCKING_ADVICE[blocking])


async def detect_blocking_calls(
    code: str, _tree: ast.Module | None = None
) -> dict[str, Any]:
    """Detect blocking calls in async code.

    Args:
        code: Python code to analyze
        _tree: Pre-parsed AST (internal optimisation)

    Returns:
        Dictionary containing blocking call analysis

    """
    if not code:
        return {"blocking_patterns": {}}

    tree, err = parse_code(code, _tree)
    if tree is None:
        return {"blocking_patterns": {}, **(err or {})}

    blocking_patterns: dict[str, Any] = {}
    recommendations: list[str] = []

    sync_func_blocking: dict[str, list[str]] = {}
    bare_sleep_blocks = not _bare_sleep_is_asyncio(tree)
    _collect_sync_function_info(tree, sync_func_blocking, bare_sleep_blocks)

    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef):
            for child in _loop_body_nodes(node):
                if isinstance(child, ast.Call):
                    _check_time_sleep(
                        child, blocking_patterns, recommendations, bare_sleep_blocks
                    )
                    _check_requests(child, blocking_patterns, recommendations)
                    _check_file_io(child, blocking_patterns, recommendations)
                    _check_sync_function_call(
                        child,
                        sync_func_blocking,
                        blocking_patterns,
                        recommendations,
                    )

    blocking_patterns["recommendations"] = sorted(set(recommendations))
    return {"blocking_patterns": blocking_patterns}


async def detect_missing_await(
    code: str, _tree: ast.Module | None = None
) -> dict[str, Any]:
    """Detect missing await keywords in async code.

    Args:
        code: Python code to analyze
        _tree: Pre-parsed AST (internal optimisation)

    Returns:
        Dictionary containing missing await analysis

    """
    if not code:
        return {"missing_awaits": {}}

    tree, err = parse_code(code, _tree)
    if tree is None:
        return {"missing_awaits": {}, **(err or {})}

    missing_awaits: dict[str, Any] = {}
    coroutine_names = {
        node.name for node in ast.walk(tree) if isinstance(node, ast.AsyncFunctionDef)
    }

    enclosing_class = _enclosing_class_coroutines(tree)

    for node in ast.walk(tree):
        if not isinstance(node, ast.AsyncFunctionDef):
            continue
        own_methods = enclosing_class.get(id(node), set())
        consumed = _consumed_names(node)
        lines = [
            call.lineno
            for call in _unawaited_calls(node.body, consumed)
            if _targets_coroutine(call, coroutine_names, own_methods)
        ]
        if lines:
            missing_awaits[node.name] = {
                "line_number": lines[0],
                "line_numbers": lines,
                "suggestion": "Add await before the coroutine call",
            }

    return {"missing_awaits": missing_awaits}


def _enclosing_class_coroutines(tree: ast.Module) -> dict[int, set[str]]:
    """Map each node inside a class, by id, to that class's async method names.

    ``self.f()`` can only reach a method of the class it is written in.
    A node in a nested class maps to the innermost class, which
    ``ast.walk`` visits last.
    """
    enclosing_class: dict[int, set[str]] = {}
    for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
        names = {
            stmt.name for stmt in cls.body if isinstance(stmt, ast.AsyncFunctionDef)
        }
        for inner in ast.walk(cls):
            enclosing_class[id(inner)] = names
    return enclosing_class


def _consumed_names(node: ast.AsyncFunctionDef) -> set[str]:
    """Return the names a function awaits or passes to a call.

    A name awaited or handed to a call (gather, create_task, ...) later
    is not a dropped coroutine. Returning it unawaited still is.
    """
    return {
        name.id
        for use in ast.walk(node)
        if isinstance(use, (ast.Await, ast.Call))
        for name in ast.walk(use)
        if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Load)
    }


def _targets_coroutine(
    call: ast.Call, coroutine_names: set[str], own_methods: set[str]
) -> bool:
    """Say whether a call targets a coroutine function.

    ``f()`` matches any ``async def f``; ``self.f()`` / ``cls.f()`` match
    only an async method of the enclosing class.
    """
    func = call.func
    if isinstance(func, ast.Name):
        return func.id in coroutine_names
    return (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id in ("self", "cls")
        and func.attr in own_methods
    )


def _unawaited_calls(body: list[ast.stmt], consumed: set[str]) -> list[ast.Call]:
    """Collect calls used as a statement or assigned to a name never read.

    Nested function and class bodies are skipped: they get their own pass.
    """
    calls: list[ast.Call] = []
    for stmt in body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(stmt, (ast.Expr, ast.Assign, ast.AnnAssign)) and isinstance(
            stmt.value, ast.Call
        ):
            targets = (
                [stmt.target]
                if isinstance(stmt, ast.AnnAssign)
                else getattr(stmt, "targets", [])
            )
            names = {t.id for t in targets if isinstance(t, ast.Name)}
            if not names & consumed:
                calls.append(stmt.value)
        for field in ("body", "orelse", "finalbody"):
            nested = getattr(stmt, field, None)
            if isinstance(nested, list):
                calls.extend(_unawaited_calls(nested, consumed))
        for handler in getattr(stmt, "handlers", []):
            calls.extend(_unawaited_calls(handler.body, consumed))
    return calls
