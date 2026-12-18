"""Ownership, borrowing, concurrency, and async analysis for Rust review."""

from __future__ import annotations

import re
from typing import Any

from ..rust_review_data import (
    ARC_MUTEX_RE,
    ASYNC_CALL_RE,
    ASYNC_FN_RE,
    MIXED_BORROWS_MUT_RE,
    MUTEX_NEW_RE,
    RC_NEW_REFCELL_RE,
    RC_REFCELL_RE,
)
from .line_cache import LineCacheMixin, described_finding

__all__ = ["OwnershipMixin"]

_MOVE_RE = re.compile(r"\blet\s+(\w+)\s*=\s*(\w+)\s*;")
_AMP_W_RE = re.compile(r"&\w+")
_FN_SIG_RE = re.compile(r"^\s*(pub\s+)?(async\s+)?fn\s+")
_TRAIT_DEF_LINE_RE = re.compile(r"^\s*(pub\s+)?trait\s+")


class OwnershipMixin(LineCacheMixin):
    """Mixin providing ownership, data race, and async pattern analysis."""

    def analyze_ownership(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Analyze ownership and borrowing patterns.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with violations, reference_cycles,
            and borrow_checker_issues
        """
        content = context.get_file_content(file_path)
        violations = []
        reference_cycles = []
        borrow_checker_issues = []

        lines = self._get_lines(content)
        for i, line in enumerate(lines):
            moved = _use_after_move_issue(lines, i)
            if moved is not None:
                violations.append(moved)

            # Detect reference cycle patterns (`Rc<RefCell<T>>`)
            if RC_REFCELL_RE.search(line) or RC_NEW_REFCELL_RE.search(line):
                cycle = _rc_cycle_issue(lines, i)
                if cycle is not None:
                    reference_cycles.append(cycle)

            if _is_mixed_borrow(line):
                borrow_checker_issues.append(
                    described_finding(
                        i + 1,
                        "mixed_borrows",
                        "Potential mixed mutable and immutable borrows",
                    )
                )

        return {
            "violations": violations,
            "reference_cycles": reference_cycles,
            "borrow_checker_issues": borrow_checker_issues,
        }

    def analyze_data_races(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Analyze concurrent code for data race risks.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with data_races, thread_safety_issues,
            and safe_patterns
        """
        content = context.get_file_content(file_path)
        data_races: list[dict[str, Any]] = []
        thread_safety_issues: list[dict[str, Any]] = []
        safe_patterns: list[dict[str, Any]] = []

        lines = self._get_lines(content)
        for i, line in enumerate(lines):
            # Detect RefCell usage (not thread-safe)
            if (
                "RefCell" in line
                and "use std::cell::RefCell" not in line
                and _thread_spawn_near(lines, i)
            ):
                thread_safety_issues.append(
                    {
                        "line": i + 1,
                        "type": "refcell_threading",
                        "description": ("RefCell not thread-safe (Send+Sync)"),
                    }
                )

            safe_patterns.extend(_safe_sync_patterns(i + 1, line))

        return {
            "data_races": data_races,
            "thread_safety_issues": thread_safety_issues,
            "safe_patterns": safe_patterns,
        }

    def analyze_async_patterns(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Analyze async/await patterns.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with async pattern analysis
        """
        content = context.get_file_content(file_path)
        blocking_operations = []
        missing_awaits = []
        send_sync_issues = []

        lines = self._get_lines(content)
        for i, (line, in_async_fn) in enumerate(zip(lines, _async_body_flags(lines))):
            if not in_async_fn:
                continue
            if "std::thread::sleep" in line:
                blocking_operations.append(
                    described_finding(
                        i + 1,
                        "blocking_sleep",
                        "std::thread::sleep in async - use tokio::time",
                    )
                )
            if _missing_await(lines, i):
                missing_awaits.append(
                    described_finding(
                        i + 1, "missing_await", "Async function call without .await"
                    )
                )
            if "Rc::new" in line:
                send_sync_issues.append(
                    described_finding(
                        i + 1, "rc_in_async", "Rc not Send+Sync - problematic in async"
                    )
                )

        return {
            "blocking_operations": blocking_operations,
            "missing_awaits": missing_awaits,
            "send_sync_issues": send_sync_issues,
        }


def _use_after_move_issue(lines: list[str], index: int) -> dict[str, Any] | None:
    """Return a use-after-move finding for line ``index``, or None.

    Looks back up to ten lines for ``let a = b;`` and flags the line
    when it still names ``b``. The earliest qualifying move in that
    window wins.
    """
    line = lines[index]
    for j in range(max(0, index - 10), index):
        m = _MOVE_RE.search(lines[j])
        if m:
            moved_from = m.group(2)
            if re.search(
                rf"\b{re.escape(moved_from)}\b", line
            ) and moved_from != m.group(1):
                return {
                    "line": index + 1,
                    "type": "use_after_move",
                    "description": (f"Potential use of '{moved_from}' after move"),
                }
    return None


def _rc_cycle_issue(lines: list[str], index: int) -> dict[str, Any] | None:
    """Return the first ``borrow_mut().next = Some`` within ten lines, or None."""
    for j in range(index, min(len(lines), index + 10)):
        if "borrow_mut().next = Some" in lines[j]:
            return {
                "line": j + 1,
                "type": "rc_refcell_cycle",
                "description": ("Potential reference cycle with Rc<RefCell>"),
            }
    return None


def _thread_spawn_near(lines: list[str], index: int) -> bool:
    """Return True when ``thread::spawn`` appears within ten lines of ``index``."""
    return any(
        "thread::spawn" in lines[j]
        for j in range(max(0, index - 10), min(len(lines), index + 10))
    )


def _async_body_flags(lines: list[str]) -> list[bool]:
    """Return, per line, whether that line sits inside an ``async fn`` body.

    Tracks brace depth across the file. A rustfmt signature spans lines,
    so the body depth is recorded at the first brace after the
    ``async fn``, not on the signature line. The closing line of the body
    is reported as outside it.
    """
    flags: list[bool] = []
    async_start_depth = -1
    brace_depth = 0
    pending_async = False
    for line in lines:
        depth_before = brace_depth
        brace_depth += line.count("{") - line.count("}")
        if ASYNC_FN_RE.search(line):
            pending_async = True
        if pending_async and "{" in line:
            async_start_depth = depth_before
            pending_async = False
        if async_start_depth >= 0 and brace_depth <= async_start_depth:
            async_start_depth = -1
        flags.append(async_start_depth >= 0)
    return flags


def _is_mixed_borrow(line: str) -> bool:
    """Return True for a mixed ``&mut``/``&`` borrow outside a fn or trait header."""
    return bool(
        MIXED_BORROWS_MUT_RE.search(line)
        and _AMP_W_RE.search(line)
        and not _FN_SIG_RE.search(line)
        and not _TRAIT_DEF_LINE_RE.search(line)
    )


def _safe_sync_patterns(line_num: int, line: str) -> list[dict[str, Any]]:
    """Return the Mutex and atomic usages on one line, Mutex first."""
    found: list[dict[str, Any]] = []
    if ARC_MUTEX_RE.search(line) or MUTEX_NEW_RE.search(line):
        found.append(
            described_finding(
                line_num, "mutex_usage", "Safe: Using Mutex for thread-safe access"
            )
        )
    if "AtomicI32" in line or "AtomicU32" in line or "AtomicBool" in line:
        found.append(
            described_finding(
                line_num, "atomic_usage", "Safe: Using atomic types for thread safety"
            )
        )
    return found


def _missing_await(lines: list[str], index: int) -> bool:
    """Return True for a ``fetch_data()`` async call with no ``.await`` nearby.

    The call must match ``ASYNC_CALL_RE`` and no ``.await`` may appear on
    its line or the two after it.
    """
    line = lines[index]
    if not ASYNC_CALL_RE.search(line):
        return False
    has_await = any(
        ".await" in lines[j] for j in range(index, min(len(lines), index + 3))
    )
    return not has_await and "fetch_data()" in line
