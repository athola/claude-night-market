#!/usr/bin/env python3
"""Say so when a turn changed code and ran no tests after the change.

Claude Code runs Stop hooks at the end of every assistant turn, not once
per session. The hook reads the turn that just ended from the tail of the
transcript and speaks only when it edited a non-documentation file and no
Bash call after the last such edit ran a test command. A turn that only
read, only edited prose, or tested its edits gets nothing.

It never blocks: the message is a systemMessage, shown to the user, and
the turn ends as it would have.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})

# Edits to these need no test run to be checked.
_DOC_SUFFIXES = frozenset({".md", ".mdx", ".rst", ".txt", ".adoc"})

# A Bash command that runs a test suite. Matched anywhere in the command,
# so `cd x && uv run pytest -q` and `make -C plugins/y test` both count.
_TEST_COMMAND = re.compile(
    r"\b(pytest|py\.test|tox|nox|unittest|jest|vitest|rspec|ctest"
    r"|(cargo|go|npm|pnpm|yarn|bun|deno|mix|mvn|gradlew?|dotnet|swift)\s+(run\s+)?test"
    r"|make\b[^|;&]*\btest)",
)

# Paths named in the message before the rest are counted.
_NAMED_PATHS = 3

# The hook's timeout in hooks.json is 1s, so only the end of the
# transcript is read. One turn's rows fit in this many bytes in practice.
_TAIL_BYTES = 512 * 1024


def _content_items(row: dict) -> list:
    message = row.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return [{"type": "text"}]
    return [item for item in content or [] if isinstance(item, dict)]


def _is_prompt(row: dict) -> bool:
    """Return True for a user row that starts a turn (not a tool result)."""
    if row.get("type") != "user" or row.get("isMeta"):
        return False
    return not any(item.get("type") == "tool_result" for item in _content_items(row))


def _tool_uses(row: dict) -> list[dict]:
    if row.get("type") != "assistant":
        return []
    return [item for item in _content_items(row) if item.get("type") == "tool_use"]


def _tool_input(tool_use: dict) -> dict:
    tool_input = tool_use.get("input")
    return tool_input if isinstance(tool_input, dict) else {}


def _edited_code_path(tool_use: dict) -> str | None:
    """Return the path a code edit touched, or None for any other tool use."""
    if tool_use.get("name") not in _EDIT_TOOLS:
        return None
    tool_input = _tool_input(tool_use)
    path = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    if Path(path).suffix.lower() in _DOC_SUFFIXES:
        return None
    return path or "(unnamed file)"


def _ran_tests(tool_use: dict) -> bool:
    if tool_use.get("name") != "Bash":
        return False
    command = _tool_input(tool_use).get("command")
    return isinstance(command, str) and bool(_TEST_COMMAND.search(command))


def _untested_edits(transcript_path: str) -> list[str]:
    """Code files the last turn edited after its last test run, oldest first.

    Walks the turn backward from its end. A test run met before any code
    edit means the final state was tested. A tail that never reaches the
    turn's prompt row with no test seen yields nothing: the test run may
    sit in the part that was cut off.
    """
    try:
        with Path(transcript_path).open("rb") as handle:
            handle.seek(0, 2)
            handle.seek(max(0, handle.tell() - _TAIL_BYTES))
            tail = handle.read().decode("utf-8", errors="replace")
    except (OSError, TypeError, ValueError):
        return []

    edited: list[str] = []
    for line in reversed(tail.splitlines()):
        try:
            row = json.loads(line)
        except ValueError:
            continue  # the first line of the tail is usually cut
        if not isinstance(row, dict):
            continue
        if _is_prompt(row):
            break
        for tool_use in reversed(_tool_uses(row)):
            if _ran_tests(tool_use):
                return list(dict.fromkeys(reversed(edited)))
            path = _edited_code_path(tool_use)
            if path:
                edited.append(path)
    else:
        return []
    return list(dict.fromkeys(reversed(edited)))


def _message(paths: list[str]) -> str:
    names = ", ".join(Path(p).name for p in paths[:_NAMED_PATHS])
    if len(paths) > _NAMED_PATHS:
        names += f" and {len(paths) - _NAMED_PATHS} more"
    noun = "file" if len(paths) == 1 else "files"
    return (
        f"[sanctum] This turn edited {len(paths)} {noun} ({names}) "
        "and ran no tests after the last edit."
    )


def main() -> None:
    """Report code edited without a later test run in the same turn."""
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        sys.exit(0)  # no payload means no transcript to judge
    if not isinstance(payload, dict) or payload.get("stop_hook_active"):
        sys.exit(0)
    paths = _untested_edits(payload.get("transcript_path", ""))
    if not paths:
        sys.exit(0)

    # Without decision="block" a Stop hook's "reason" is not shown to anyone,
    # so the note goes out as the user-visible systemMessage.
    print(json.dumps({"systemMessage": _message(paths)}))
    sys.exit(0)


if __name__ == "__main__":
    main()
