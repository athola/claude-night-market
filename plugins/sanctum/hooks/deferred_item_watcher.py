#!/usr/bin/env python3
"""PostToolUse safety-net hook for deferred-item capture.

PURE LEDGER WRITER: no gh calls, no network I/O.
Detects deferral signals in watched skill outputs and writes
entries to the session ledger. The Stop hook does the filing.
"""

from __future__ import annotations

import json
import os
import re
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

from _ledger_utils import get_ledger_path
from _vendored_leyline_atomic_file import file_lock, write_atomic

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

WATCH_LIST = {
    "war-room",
    "brainstorm",
    "scope-guard",
    "feature-review",
    "unified-review",
    "rollback-reviewer",
}

# Skills renamed off a command's shared id (#1055) keep their old name as
# the deferral source, so the watch and the GitHub labels stay unchanged.
RENAMED_SKILLS = {
    "war-room-playbook": "war-room",
    "unified-review-playbook": "unified-review",
}

DEFERRAL_PATTERNS = re.compile(
    r"\[Deferred\]"
    r"|out of scope"
    r"|not yet applicable"
    r"|future cycle"
    r"|(?<!\w)rejected(?!\w)"
    r"|(?<!\w)deferred(?!\w)",
    re.IGNORECASE,
)

# [ \t]*, not \s*: \s crossed the newline and took the next line as title.
_DEFERRED_MARKER_RE = re.compile(r"\[Deferred\][ \t]*(.*)", re.IGNORECASE)
_PREFIX_RE = re.compile(r"^\[Deferred\]\s*", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _normalize_title(title: str) -> str:
    """Strip any leading '[Deferred] ' prefix and surrounding whitespace."""
    return _PREFIX_RE.sub("", title).strip()


def read_ledger(path: Path) -> list[dict]:
    """Read existing ledger entries from *path*.

    Returns an empty list if the file does not exist or is corrupt.
    """
    try:
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
        return []
    except (json.JSONDecodeError, OSError) as exc:
        sys.stderr.write(f"deferred_item_watcher: ledger corrupt at {path}: {exc}\n")
        return []


def write_ledger_entry(path: Path, entry: dict) -> None:
    """Append *entry* to the ledger at *path*.

    The entry's title is normalised (any '[Deferred] ' prefix stripped)
    before storage so that dedup logic works consistently.
    """
    # Normalise the title before persisting
    if "title" in entry:
        entry = dict(entry)
        entry["title"] = _normalize_title(entry["title"])

    with file_lock(path):
        entries = _entries_or_quarantine(path)
        entries.append(entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(path, json.dumps(entries, indent=2), mode=None)


def _entries_or_quarantine(path: Path) -> list[dict]:
    """Return the ledger's entries, moving an unreadable ledger aside.

    Appending to an empty list in place of a corrupt file would drop every
    unfiled item it held, so the bytes are kept at ``<name>.corrupt``.
    """
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        data = None
    if isinstance(data, list):
        return data
    aside = path.with_name(path.name + ".corrupt")
    path.replace(aside)
    sys.stderr.write(f"deferred_item_watcher: unreadable ledger kept at {aside}\n")
    return []


# ---------------------------------------------------------------------------
# Signal detection
# ---------------------------------------------------------------------------


def scan_for_deferrals(text: str) -> bool:
    """Return True if *text* contains any deferral signal."""
    return bool(DEFERRAL_PATTERNS.search(text))


def extract_deferred_titles(text: str) -> list[str]:
    """Extract titles from ``[Deferred] <title>`` markers in *text*.

    Falls back to ``["Untitled deferred item"]`` when a deferral signal
    is present but no explicit markers exist (including when all markers
    have empty titles after stripping).
    """
    titles: list[str] = []
    for match in _DEFERRED_MARKER_RE.finditer(text):
        raw = match.group(1).strip()
        if raw:
            titles.append(raw)
        else:
            titles.append("Untitled deferred item")
    if not titles and scan_for_deferrals(text):
        return ["Untitled deferred item"]
    return titles


# ---------------------------------------------------------------------------
# Entry-point logic
# ---------------------------------------------------------------------------


_SAFE_SKILL_COMPONENT = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")


def _parse_skill_name(tool_input: dict) -> str:
    """Extract the bare skill name from tool input.

    Handles both ``"skill": "name"`` and ``"skill": "plugin:name"`` forms.
    Sanitizes non-empty output to prevent path-traversal (consistent with
    abstract/hooks/shared/skill_utils.py).
    """
    skill_ref = str(tool_input.get("skill", ""))
    # Strip optional plugin prefix (e.g. "sanctum:war-room" -> "war-room")
    if ":" in skill_ref:
        skill_ref = skill_ref.split(":", 1)[1].strip()
    else:
        skill_ref = skill_ref.strip()
    # Empty values are harmless (won't match WATCH_LIST); sanitize non-empty
    if skill_ref and not _SAFE_SKILL_COMPONENT.match(skill_ref):
        return "unknown"
    return RENAMED_SKILLS.get(skill_ref, skill_ref)


def _coerce_tool_input(value: object) -> dict:
    """Normalize ``tool_input`` to a dict regardless of source.

    Stdin delivers it already parsed, and the legacy env var delivers a JSON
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


def _cursor_tool_response(tool_output: object) -> object:
    """Map Cursor's ``tool_output`` onto the ``tool_response`` shape.

    Cursor sends no ``tool_response``. It sends ``tool_output`` as a JSON
    string such as ``{"exitCode":0,"stdout":"..."}``
    (https://docs.grok.com/build/agents-window/hooks.md). An object is
    returned parsed. Anything else is kept as raw text under ``output``,
    the key a 2026-11-20 probe of real Cursor returned.
    """
    if not isinstance(tool_output, str):
        return tool_output
    try:
        parsed = json.loads(tool_output)
    except ValueError:
        parsed = None
    return parsed if isinstance(parsed, dict) else {"output": tool_output}


def read_payload() -> dict:
    """Read the PostToolUse payload Claude Code delivers as JSON on stdin.

    Falls back to the legacy ``CLAUDE_TOOL_*`` environment variables when
    stdin is empty, so the existing test harness and older callers keep
    working.

    Returns ``tool_name`` as a ``str`` and ``tool_input`` as a ``dict`` on
    every path, including a stdin payload that omits them or sends them as
    null. Callers index both without checking.

    Sync note: parallels ``leyline/hooks/noqa_guard._read_payload`` and
    ``abstract/hooks/shared/hook_io.read_hook_payload``. Plugin isolation
    forbids a cross-plugin import, so the three copies must change together.
    ``tests/unit/test_hook_payload_readers.py`` at the repo root is what
    makes that requirement fail a run instead of a review.
    """
    raw = ""
    try:
        if not sys.stdin.isatty():
            raw = sys.stdin.read()
    except (OSError, ValueError):
        raw = ""

    payload: object = None
    if raw.strip():
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            # Warn so a real ingestion failure is not silently identical to a
            # non-watched skill: the env-var fallback below is empty on a real
            # PostToolUse invocation, so a swallowed decode error would skip
            # capture with no signal. Mirrors noqa_guard's stderr behavior.
            sys.stderr.write(
                f"deferred_item_watcher: ignoring malformed stdin JSON: {exc}\n"
            )
            payload = None

    if (
        isinstance(payload, dict)
        and "tool_response" not in payload
        and "tool_output" in payload
    ):
        payload["tool_response"] = _cursor_tool_response(payload["tool_output"])

    if not isinstance(payload, dict):
        payload = {
            "tool_name": os.environ.get("CLAUDE_TOOL_NAME", ""),
            "tool_input": os.environ.get("CLAUDE_TOOL_INPUT", "{}"),
            "tool_response": os.environ.get("CLAUDE_TOOL_OUTPUT", ""),
        }

    return {
        **payload,
        "tool_name": payload.get("tool_name") or "",
        "tool_input": _coerce_tool_input(payload.get("tool_input", {})),
        "tool_response": payload.get("tool_response") or "",
    }


def _string_leaves(value: object) -> list[str]:
    """Every string inside ``value``, depth first, in document order."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [leaf for item in value.values() for leaf in _string_leaves(item)]
    if isinstance(value, list):
        return [leaf for item in value for leaf in _string_leaves(item)]
    return [] if value is None else [str(value)]


def _response_text(payload: dict) -> str:
    """Return ``tool_response`` as text (the runtime sends dict or str).

    A dict or list is read as the leaves it holds, joined by newlines. A
    non-string scalar is converted by str() and None is dropped. Serializing
    it instead would escape each newline, and a marker's title would run on
    to the end.
    """
    return "\n".join(_string_leaves(payload.get("tool_response", "")))


def should_process(payload: dict | None = None) -> bool:
    """Return True only when the current tool invocation should be examined.

    Checks:
    1. ``tool_name`` == "Skill"
    2. The skill name (bare, without plugin prefix) is in WATCH_LIST

    The payload is read from stdin (with a legacy ``CLAUDE_TOOL_*`` env-var
    fallback) when not supplied by the caller.
    """
    if payload is None:
        payload = read_payload()

    if payload.get("tool_name", "") != "Skill":
        return False

    tool_input = payload.get("tool_input", {})
    if not isinstance(tool_input, dict):
        return False

    skill_name = _parse_skill_name(tool_input)
    return skill_name in WATCH_LIST


def main() -> None:
    """PostToolUse hook entry point.

    Orchestration:
    1. Read the payload (stdin JSON, env-var fallback).
    2. Check should_process(): skip if not a watched skill.
    3. scan_for_deferrals() on the tool response.
    4. If signals found, extract titles and write ledger entries.
    """
    payload = read_payload()
    if not should_process(payload):
        sys.exit(0)

    tool_output = _response_text(payload)

    if not scan_for_deferrals(tool_output):
        sys.exit(0)

    # read_payload already coerced tool_input to a dict at the stdin boundary.
    source = _parse_skill_name(payload["tool_input"])
    titles = extract_deferred_titles(tool_output)
    ledger_path = get_ledger_path()
    timestamp = datetime.now(tz=timezone.utc).isoformat()

    for title in titles:
        entry = {
            "title": title,
            "source": source,
            "filed": False,
            "timestamp": timestamp,
        }
        write_ledger_entry(ledger_path, entry)


if __name__ == "__main__":
    try:
        main()
    except (
        json.JSONDecodeError,
        OSError,
        KeyError,
        TypeError,
        AttributeError,
        ValueError,
        RuntimeError,
    ):
        sys.stderr.write(f"deferred_item_watcher: {traceback.format_exc()}")
    except Exception:
        sys.stderr.write(f"deferred_item_watcher: unexpected: {traceback.format_exc()}")
