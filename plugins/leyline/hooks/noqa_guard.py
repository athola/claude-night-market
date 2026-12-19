#!/usr/bin/env python3
"""PreToolUse hook: block inline lint suppression directives.

Scans Edit and Write tool inputs for inline lint suppression
comments across multiple languages:

- Python: ``# noqa``, ``# type: ignore``, ``# pylint: disable``,
  ``# ruff: noqa``, ``# flake8: noqa``, ``# pyright: ignore``
- Rust: ``#[allow(...)]`` and ``#![allow(...)]``
- JavaScript/TypeScript: ``eslint-disable``, ``@ts-ignore``,
  ``@ts-expect-error``
- Go: ``//nolint``

Policy: inline suppressions hide issues from reviewers. Use
project-level config files instead (pyproject.toml per-file-ignores,
.eslintrc, Cargo.toml, etc.).

Only suppressions the edit adds are refused. One already in the file is
not the editor's to answer for, and refusing every edit near it blocks
unrelated work: an Edit is compared with its ``old_string``, a Write
with the file it replaces.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import sys
from collections import Counter
from typing import Any

# Each tuple: (compiled pattern, label for the message)
_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Python
    (re.compile(r"#\s*noqa\b"), "# noqa"),
    (re.compile(r"#\s*type:\s*ignore"), "# type: ignore"),
    (re.compile(r"#\s*pylint:\s*disable"), "# pylint: disable"),
    # File-level forms silence every line in the file.
    (re.compile(r"#\s*(?:ruff|flake8):\s*noqa\b"), "# ruff/flake8: noqa"),
    (re.compile(r"#\s*pyright:\s*ignore"), "# pyright: ignore"),
    # Rust: outer #[allow] and the crate- or module-wide inner #![allow]
    (re.compile(r"#!?\[allow\("), "#[allow(...)]"),
    # JavaScript / TypeScript
    (re.compile(r"(?://|/\*)\s*eslint-disable"), "eslint-disable"),
    (re.compile(r"//\s*@ts-ignore"), "@ts-ignore"),
    (re.compile(r"//\s*@ts-expect-error"), "@ts-expect-error"),
    # Go
    (re.compile(r"//\s*nolint"), "//nolint"),
]


def _directive(line: str) -> tuple[str, str] | None:
    """Return the suppression on *line* as ``(key, label)``, or None.

    The key runs from the earliest marker on the line to its end, so a
    second marker placed in front of an existing one changes the key.
    """
    hits = [
        (match.start(), label)
        for pattern, label in _PATTERNS
        for match in [pattern.search(line)]
        if match
    ]
    if not hits:
        return None
    start, label = min(hits)
    return line[start:].strip(), label


def added_suppressions(new_text: str, old_text: str) -> list[str]:
    """Return the suppressions in *new_text* that *old_text* did not have.

    A suppressed line in the new text is kept when the identical line was
    already there, which covers moved or reordered lines, or when it
    replaces one line of the old text whose directive it repeats, which
    covers a code change on an already suppressed line. Any other
    suppressed line is new: moving a directive onto different code is.
    """
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    unchanged: Counter[str] = Counter(
        line.strip() for line in old_lines if _directive(line)
    )
    paired: dict[int, int] = {}
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            paired.update(zip(range(j1, j2), range(i1, i2)))

    hits: list[str] = []
    for j, line in enumerate(new_lines):
        hit = _directive(line)
        if hit is None:
            continue
        key = line.strip()
        if unchanged[key] > 0:
            unchanged[key] -= 1
            continue
        old_index = paired.get(j)
        if old_index is not None:
            old_hit = _directive(old_lines[old_index])
            if old_hit is not None and old_hit[0] == hit[0]:
                continue
        hits.append(f"  line {j + 1} ({hit[1]}): {key[:80]}")
    return hits


def _existing_text(file_path: object) -> str:
    """Read the file a Write replaces, or "" when there is none."""
    if not isinstance(file_path, str) or not file_path:
        return ""
    try:
        with open(file_path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:  # a new file, or one we cannot read: nothing to keep
        return ""


def _coerce_tool_input(value: Any) -> dict[str, Any]:
    """Normalize ``tool_input`` to a dict regardless of source.

    Stdin delivers it already parsed. The legacy env var delivers a JSON
    string. A non-object value collapses to an empty dict rather than
    raising, matching the lenient behavior the hooks relied on.
    """
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _read_payload() -> dict[str, Any]:
    """Read the PreToolUse payload Claude Code delivers as JSON on stdin.

    Falls back to the legacy ``CLAUDE_TOOL_NAME`` / ``CLAUDE_TOOL_INPUT``
    environment variables when stdin is empty, so the existing test
    harness and any older callers keep working.

    Returns ``tool_name`` as a ``str`` and ``tool_input`` as a ``dict`` on
    every path, including a stdin payload that omits them or sends them as
    null. Callers index both without checking.

    Sync note: this stdin-unless-tty / decode-or-warn / env-fallback shape is
    duplicated by ``sanctum/hooks/deferred_item_watcher.read_payload`` and
    ``abstract/hooks/shared/hook_io.read_hook_payload``. Plugin isolation
    forbids a cross-plugin import, so the three copies must be changed
    together. ``tests/unit/test_hook_payload_readers.py`` at the repo root
    is what makes that requirement fail a run instead of a review.
    """
    raw = ""
    try:
        if not sys.stdin.isatty():
            raw = sys.stdin.read()
    except (OSError, ValueError):
        raw = ""

    payload: Any = None
    if raw.strip():
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            # Fail-open is intentional (crash-proof), but log so a disabled
            # guard is distinguishable from an idle one.
            sys.stderr.write(f"noqa_guard: malformed stdin payload: {exc}\n")
            payload = None

    if not isinstance(payload, dict):
        payload = {
            "tool_name": os.environ.get("CLAUDE_TOOL_NAME", ""),
            "tool_input": os.environ.get("CLAUDE_TOOL_INPUT", ""),
        }

    return {
        **payload,
        "tool_name": payload.get("tool_name") or "",
        "tool_input": _coerce_tool_input(payload.get("tool_input", {})),
    }


def _replacements(tool_input: dict[str, Any]) -> list[tuple[object, object]]:
    """Return each (new text, text it replaces) pair the tool would write.

    Read the fields present, not the tool name: Cursor maps an Edit
    matcher to Write, and its string-replace input uses `path`. MultiEdit
    carries its pairs in ``edits``.
    """
    edits = tool_input.get("edits")
    if isinstance(edits, list):
        return [
            (edit.get("new_string", ""), edit.get("old_string", ""))
            for edit in edits
            if isinstance(edit, dict)
        ]
    if "new_string" in tool_input:
        return [(tool_input.get("new_string", ""), tool_input.get("old_string", ""))]
    path = tool_input.get("file_path") or tool_input.get("path")
    return [(tool_input.get("content", ""), _existing_text(path))]


def main() -> None:
    """Check tool input for lint suppression directives.

    Reads the PreToolUse payload (``tool_name``, ``tool_input``) from the
    JSON object Claude Code provides on stdin, with a legacy
    ``CLAUDE_TOOL_*`` env-var fallback for the test harness.
    """
    payload = _read_payload()
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {})
    if tool_name not in ("Edit", "Write", "MultiEdit") or not isinstance(
        tool_input, dict
    ):
        print(json.dumps({}))
        return

    hits: list[str] = []
    for text_to_check, previous in _replacements(tool_input):
        if isinstance(text_to_check, str) and text_to_check:
            hits += added_suppressions(
                text_to_check, previous if isinstance(previous, str) else ""
            )
    if not hits:
        print(json.dumps({}))
        return

    msg = (
        "BLOCKED: inline lint suppression comments are not allowed.\n"
        "Fix the issue directly, or add the rule to the project\n"
        "config file (pyproject.toml per-file-ignores, .eslintrc,\n"
        "Cargo.toml, etc.).\n\n"
        "Detected suppressions:\n" + "\n".join(hits)
    )
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": msg,
                }
            }
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Crash-proof: never block on hook errors, but log for debugging
        print(f"noqa_guard: hook error: {exc}", file=sys.stderr)
        print(json.dumps({}))
        sys.exit(0)
