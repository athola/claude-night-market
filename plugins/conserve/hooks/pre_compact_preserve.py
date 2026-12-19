#!/usr/bin/env python3
"""PreCompact hook to preserve critical context before compression.

This hook runs before Claude Code's context compression (triggered by /compact
or automatic threshold). It saves critical information to external files so
it can be recovered after compression.

What gets preserved:
- Active file paths and recent edits
- Key decisions made in conversation
- Error patterns encountered and resolved
- Pending work items

Environment variables:
- CLAUDE_CONFIG_DIR, then CLAUDE_HOME: Claude configuration directory
- CLAUDE_CODE_SESSION_ID: Current session identifier
"""

from __future__ import annotations

import json
import logging
import re
import sys
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

# D-05: shared resolver is at hooks/shared/session_file.py.
sys.path.insert(0, str(Path(__file__).parent))
from shared.content_blocks import block_text
from shared.session_file import (
    claude_config_dir,
    current_session_id,
    resolve_session_file,  # noqa: E402 - hook script must inject sys.path before importing sibling shared/ module
)

logger = logging.getLogger(__name__)

# Maximum recent turns to analyze for preservation
_MAX_TURNS_ANALYZED = 50

# Maximum file paths to preserve
_MAX_FILE_PATHS = 20

# Patterns for extracting important information
# Delimiters are lookarounds so a single space between two paths is not
# consumed by the first match, which made findall skip every other path.
_FILE_PATH_PATTERN = re.compile(
    r"(?:^|(?<=[\s\"']))([/~][\w/.-]+\.(?:py|md|json|yaml|yml|toml|txt|sh)"
    r"|[\w-]+\.[\w]{1,4})(?=$|[\s\"'])"
)
_DECISION_PATTERN = re.compile(
    r"(?:decision|decided|chose|selected|will use|going with|settled on)"
    r"[:\s]+(.{10,100})",
    re.IGNORECASE,
)
_ERROR_PATTERN = re.compile(
    r"(?:error|exception|failed|failure)[:\s]+(.{10,150})",
    re.IGNORECASE,
)


def get_archive_dir() -> Path:
    """Get or create the context archive directory."""
    claude_dir = claude_config_dir()
    archive_dir = claude_dir / "context-archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    return archive_dir


def extract_recent_content(
    session_file: Path, max_turns: int = _MAX_TURNS_ANALYZED
) -> list[dict]:
    """Extract recent conversation content from session file."""
    try:
        file_size = session_file.stat().st_size
        # Read last ~500KB which should cover recent turns
        read_size = min(file_size, 500_000)

        with open(session_file, encoding="utf-8", errors="replace") as f:
            if file_size > read_size:
                f.seek(file_size - read_size)
                f.readline()  # Skip partial line
            content = f.read()

        entries = []
        for raw_line in content.splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                entry = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            # Claude Code session rows keep role and content under
            # "message"; flat {"role", "content"} rows are also accepted.
            message = entry.get("message") if isinstance(entry, dict) else None
            if isinstance(message, dict):
                entry = message
            if isinstance(entry, dict) and entry.get("role") in ("user", "assistant"):
                entries.append(entry)

        return entries[-max_turns:]

    except OSError as e:
        logger.debug("Could not read session file: %s", e)
        return []


def _entry_texts(entry: dict, tool_output: bool = True) -> Iterator[str]:
    """Yield every non-empty piece of text in one conversation entry.

    ``content`` is a string or a list of blocks, and a block is a bare
    string or a dict. With *tool_output*, a dict block is read through
    ``block_text``, which includes the list-shaped output of a
    ``tool_result``. Without it, only the block's own ``text`` is read.
    """
    content = entry.get("content", "")
    if isinstance(content, str):
        if content:
            yield content
        return
    if not isinstance(content, list):
        return
    for block in content:
        if isinstance(block, dict):
            text = block_text(block) if tool_output else block.get("text")
        else:
            text = block
        if isinstance(text, str) and text:
            yield text


def extract_file_paths(entries: list[dict]) -> list[str]:
    """Extract file paths mentioned in conversation."""
    file_paths = {
        match
        for entry in entries
        for text in _entry_texts(entry)
        for match in _FILE_PATH_PATTERN.findall(text)
    }

    # Filter to existing files and limit
    valid_paths: list[str] = []
    for path in file_paths:
        try:
            expanded = Path(path).expanduser()
            if expanded.exists() and len(valid_paths) < _MAX_FILE_PATHS:
                valid_paths.append(str(expanded))
        # RuntimeError: expanduser on "~name/..." when name has no home.
        except (OSError, ValueError, RuntimeError):
            continue

    return valid_paths


def _extract_matches(
    entries: list[dict], pattern: re.Pattern[str], tool_output: bool
) -> list[str]:
    """Collect up to two matches per text block, ten in total."""
    found: list[str] = []
    for entry in entries:
        for text in _entry_texts(entry, tool_output):
            found.extend(pattern.findall(text)[:2])
    return found[:10]


def extract_decisions(entries: list[dict]) -> list[str]:
    """Extract key decisions from conversation.

    Tool output is skipped: file contents and search hits say "selected"
    and "will use" often enough to fill the cap with text nobody decided.
    """
    return _extract_matches(entries, _DECISION_PATTERN, tool_output=False)


def extract_errors(entries: list[dict]) -> list[str]:
    """Extract error patterns from conversation, tool output included."""
    return _extract_matches(entries, _ERROR_PATTERN, tool_output=True)


def save_preserved_context(
    file_paths: list[str],
    decisions: list[str],
    errors: list[str],
    trigger: str,
) -> Path:
    """Save preserved context to archive file."""
    archive_dir = get_archive_dir()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    session_id = (current_session_id() or "unknown")[:8]
    archive_file = archive_dir / f"pre-compact-{timestamp}-{session_id}.md"

    content_lines = [
        "# Context Preservation Archive",
        "",
        f"**Timestamp:** {datetime.now(timezone.utc).isoformat()}",
        f"**Trigger:** {trigger}",
        f"**Session:** {session_id}",
        "",
        "## Active Files",
        "",
    ]

    if file_paths:
        for path in file_paths:
            content_lines.append(f"- `{path}`")
    else:
        content_lines.append("_No files tracked_")

    content_lines.extend(
        [
            "",
            "## Key Decisions",
            "",
        ]
    )

    if decisions:
        for decision in decisions:
            content_lines.append(f"- {decision.strip()}")
    else:
        content_lines.append("_No decisions tracked_")

    content_lines.extend(
        [
            "",
            "## Errors Encountered",
            "",
        ]
    )

    if errors:
        for error in errors:
            content_lines.append(f"- {error.strip()}")
    else:
        content_lines.append("_No errors tracked_")

    content_lines.extend(
        [
            "",
            "---",
            "",
            "To restore context, read this file and the files listed above.",
        ]
    )

    archive_file.write_text("\n".join(content_lines), encoding="utf-8")
    return archive_file


def cleanup_old_archives(keep_count: int = 10) -> None:
    """Remove old archive files, keeping only the most recent."""
    archive_dir = get_archive_dir()
    archives = sorted(
        archive_dir.glob("pre-compact-*.md"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    for old_archive in archives[keep_count:]:
        try:
            old_archive.unlink()
            logger.debug("Removed old archive: %s", old_archive)
        except OSError as e:
            logger.warning("Could not remove old archive %s: %s", old_archive, e)


def main() -> int:
    """Execute PreCompact hook."""
    # Read hook input
    try:
        hook_input = json.load(sys.stdin)
    except json.JSONDecodeError:
        hook_input = {}
    if not isinstance(hook_input, dict):
        hook_input = {}

    trigger = hook_input.get("trigger", "manual")

    # Find and analyze session
    session_file = resolve_session_file(hook_input.get("transcript_path"))
    if not session_file:
        logger.debug("No session file found, skipping preservation")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreCompact"}}))
        return 0

    entries = extract_recent_content(session_file)
    if not entries:
        logger.debug("No content to preserve")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreCompact"}}))
        return 0

    # Extract information
    file_paths = extract_file_paths(entries)
    decisions = extract_decisions(entries)
    errors = extract_errors(entries)

    # Save archive
    archive_file = save_preserved_context(file_paths, decisions, errors, trigger)

    # Cleanup old archives
    cleanup_old_archives()

    # Output with summary
    output = {
        "hookSpecificOutput": {
            "hookEventName": "PreCompact",
            "additionalContext": (
                f"Context preserved to {archive_file}\n"
                f"- {len(file_paths)} files tracked\n"
                f"- {len(decisions)} decisions saved\n"
                f"- {len(errors)} errors logged\n"
                f"Archive location: .claude/context-archive/"
            ),
            "archivePath": str(archive_file),
        }
    }

    print(json.dumps(output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
