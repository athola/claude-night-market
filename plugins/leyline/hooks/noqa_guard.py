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


def _neighbor_table(lines: list[str]) -> list[tuple[str, str]]:
    """Return, for each line, the nearest non-blank lines before and after.

    Two linear passes, so a lookup costs nothing per suppressed line.
    """
    stripped = [line.strip() for line in lines]
    before: list[str] = []
    last = ""
    for text in stripped:
        before.append(last)
        if text:
            last = text
    after: list[str] = [""] * len(stripped)
    last = ""
    for index in range(len(stripped) - 1, -1, -1):
        after[index] = last
        if stripped[index]:
            last = stripped[index]
    return list(zip(before, after))


def _positional_pairs(old_lines: list[str], new_lines: list[str]) -> dict[int, int]:
    """Pair new lines with old ones by position inside the changed middle.

    The common prefix and suffix are removed. When what is left has the
    same length on both sides, the n-th changed new line replaced the
    n-th changed old line: the shape of a code change on a line.
    """
    limit = min(len(old_lines), len(new_lines))
    prefix = 0
    while prefix < limit and old_lines[prefix] == new_lines[prefix]:
        prefix += 1
    suffix = 0
    while (
        suffix < limit - prefix
        and old_lines[len(old_lines) - 1 - suffix]
        == new_lines[len(new_lines) - 1 - suffix]
    ):
        suffix += 1
    old_mid = len(old_lines) - prefix - suffix
    new_mid = len(new_lines) - prefix - suffix
    if old_mid != new_mid:
        return {}
    return {prefix + k: prefix + k for k in range(new_mid)}


def _bare_lines(lines: list[str], hits: list[tuple[str, str] | None]) -> Counter[str]:
    """Count the non-blank lines that carry no directive."""
    return Counter(
        line.strip() for line, hit in zip(lines, hits) if hit is None and line.strip()
    )


def _moved_from(
    old_lines: list[str],
    old_hits: list[tuple[str, str] | None],
    new_lines: list[str],
    new_hits: list[tuple[str, str] | None],
) -> set[int]:
    """Return the old suppressed lines whose code is now there without it.

    The new text has that code bare more often than the old one did, so
    the directive left it: a move. After an edit of the suppressed line
    the old code is gone.
    """
    was_bare = _bare_lines(old_lines, old_hits)
    now_bare = _bare_lines(new_lines, new_hits)
    moved: set[int] = set()
    for index, hit in enumerate(old_hits):
        if hit is None:
            continue
        line = old_lines[index].strip()
        code = line[: len(line) - len(hit[0])].rstrip()  # hit[0] ends the line
        if now_bare[code] > was_bare[code]:
            moved.add(index)
    return moved


def added_suppressions(new_text: str, old_text: str) -> list[str]:
    """Return the suppressions in *new_text* that *old_text* did not have.

    No directive may appear more often than the old text had it. Within
    that cap, a suppressed line is kept when the identical line was
    already there (a moved or reordered line), when it replaced an old
    line carrying the same directive at the same position in the changed
    region (a code change on a suppressed line), or when an old line
    with the same directive had the same non-blank neighbor above or
    below. The last two do not count for an old line whose code is still
    there without the directive, which was moved onto other code. Every
    step is linear, since the hook has a 3 s budget and a Write can
    replace a whole file.
    """
    new_lines = new_text.splitlines()
    new_hits = [_directive(line) for line in new_lines]
    found: list[tuple[int, tuple[str, str]]] = [
        (j, hit) for j, hit in enumerate(new_hits) if hit is not None
    ]
    if not found:
        return []

    old_lines = old_text.splitlines()
    old_hits = [_directive(line) for line in old_lines]
    old_table = _neighbor_table(old_lines)
    new_table = _neighbor_table(new_lines)
    moved = _moved_from(old_lines, old_hits, new_lines, new_hits)
    allowance: Counter[str] = Counter(hit[0] for hit in old_hits if hit is not None)
    unchanged: Counter[str] = Counter()
    anchors: Counter[tuple[str, str]] = Counter()
    for i, old_hit in enumerate(old_hits):
        if old_hit is None:
            continue
        unchanged[old_lines[i].strip()] += 1
        before, after = ("", "") if i in moved else old_table[i]
        # An empty neighbor is the edge of the text, not a line to anchor on.
        if before:
            anchors[(old_hit[0], "^" + before)] += 1
        if after:
            anchors[(old_hit[0], "$" + after)] += 1
    paired = _positional_pairs(old_lines, new_lines)

    kept: set[int] = set()
    for j, (key, _label) in found:
        text = new_lines[j].strip()
        if unchanged[text] > 0 and allowance[key] > 0:
            unchanged[text] -= 1
            allowance[key] -= 1
            kept.add(j)

    hits: list[str] = []
    for j, (key, label) in found:
        if j in kept:
            continue
        text = new_lines[j].strip()
        if allowance[key] > 0:
            old_index = paired.get(j)
            old_hit = old_hits[old_index] if old_index is not None else None
            if old_hit is not None and old_hit[0] == key and old_index not in moved:
                allowance[key] -= 1
                continue
            before, after = new_table[j]
            candidates = [(key, "^" + before)] if before else []
            candidates += [(key, "$" + after)] if after else []
            anchor = next((a for a in candidates if anchors[a] > 0), None)
            if anchor is not None:
                anchors[anchor] -= 1
                allowance[key] -= 1
                continue
        hits.append(f"  line {j + 1} ({label}): {text[:80]}")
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
