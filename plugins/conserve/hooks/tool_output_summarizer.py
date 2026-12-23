#!/usr/bin/env python3
"""PostToolUse hook to monitor and warn about tool output bloat.

This hook tracks cumulative tool output size and warns when it crosses
into a higher pressure band than it last announced for the session. It
also archives a single large Bash or Grep result that Claude Code did not
already save, so the original survives /clear (see context_retrieve.py).

Environment variables:
- CLAUDE_CONFIG_DIR, then CLAUDE_HOME: Claude configuration directory
- CLAUDE_CODE_SESSION_ID: Current session identifier
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import shlex
import sys
import time
from pathlib import Path
from typing import Any

# D-05: shared resolver is at hooks/shared/session_file.py.
sys.path.insert(0, str(Path(__file__).parent))
from shared._vendored_leyline_atomic_file import write_atomic
from shared.band_state import announce_on_rise
from shared.session_file import (
    resolve_session_file,  # noqa: E402 - hook script must inject sys.path before importing sibling shared/ module
)

logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
logger = logging.getLogger(__name__)

# Threshold for warning about accumulated output (bytes)
# ~100KB of text is roughly 25K tokens, which is 2.5% of 1M context
BLOAT_WARNING_THRESHOLD = 100_000

# CCR (reversible compression): a single tool output at or above this many
# characters is archived to an external cache so the original can be fetched
# on demand via context_retrieve.py. ~25K chars is roughly 6K tokens.
# Override with CONSERVE_CCR_THRESHOLD.
CCR_THRESHOLD_DEFAULT = 25_000
CCR_HANDLE_HEX_LEN = 12
# Resolved at import so the hint is a command the model's Bash can run; that
# shell has no CLAUDE_PLUGIN_ROOT to expand.
RETRIEVE_SCRIPT = (
    Path(__file__).resolve().parent.parent / "scripts" / "context_retrieve.py"
)
ARCHIVE_SUBDIR = Path(".claude") / "context-archive"

# Archives accumulate across sessions and /clears with nothing to prune them.
# A retention sweep deletes handles older than this many days. Override with
# CONSERVE_CCR_RETENTION_DAYS. The sweep runs opportunistically (see below).
CCR_RETENTION_DAYS_DEFAULT = 7
SECONDS_PER_DAY = 86_400
# Probability that an archive write also triggers a retention sweep. Keeps the
# directory scan off the hot path of most hook invocations while still pruning
# regularly over a session's many large outputs.
CCR_CLEANUP_PROBABILITY = 0.1


__all__ = ["resolve_session_file"]


def _get_ccr_int_setting(env_var: str, default: int, warn_name: str) -> int:
    """Read an integer CCR setting from the environment with a logged fallback."""
    raw = os.environ.get(env_var)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("Invalid %s=%r; using default", warn_name, raw)
        return default


def get_ccr_threshold() -> int:
    """Return the single-output archive threshold in characters."""
    return _get_ccr_int_setting(
        "CONSERVE_CCR_THRESHOLD", CCR_THRESHOLD_DEFAULT, "CONSERVE_CCR_THRESHOLD"
    )


def get_ccr_retention_days() -> int:
    """Return the archive retention window in days."""
    return _get_ccr_int_setting(
        "CONSERVE_CCR_RETENTION_DAYS",
        CCR_RETENTION_DAYS_DEFAULT,
        "CONSERVE_CCR_RETENTION_DAYS",
    )


def context_archive_cleanup(
    archive_dir: Path | str, max_age_days: int | None = None
) -> int:
    """Delete CCR archives older than *max_age_days* and return the count removed.

    Only files matching the ``ccr-*.txt`` handle pattern are considered, so a
    user's own notes dropped in the archive dir are never touched. A missing
    directory is a no-op (returns 0). Per-file errors are logged and skipped so
    one unreadable archive cannot abort the sweep.
    """
    if max_age_days is None:
        max_age_days = get_ccr_retention_days()
    archive_dir = Path(archive_dir)
    if not archive_dir.is_dir():
        return 0

    cutoff = time.time() - max_age_days * SECONDS_PER_DAY
    removed = 0
    for path in archive_dir.glob("ccr-*.txt"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except OSError as exc:
            logger.warning("CCR cleanup could not remove %s: %s", path, exc)
    return removed


def should_archive(text: str, threshold: int | None = None) -> bool:
    """Return True when *text* is large enough to archive for retrieval."""
    if threshold is None:
        threshold = get_ccr_threshold()
    return len(text) >= threshold


def extract_tool_response_text(hook_input: dict[str, Any]) -> str:
    """Extract the textual tool output from a PostToolUse payload.

    Handles the shapes Claude Code emits for ``tool_response``: a bare
    string, or a dict (Bash -> stdout/stderr, Read/Grep -> content). Unknown
    dict shapes fall back to a JSON dump so nothing is silently dropped.
    """
    resp = hook_input.get("tool_response")
    if resp is None:
        return ""
    if isinstance(resp, str):
        return resp
    if isinstance(resp, dict):
        read_file = resp.get("file")
        if isinstance(read_file, dict):
            content = read_file.get("content")
            if isinstance(content, str):
                return content
        parts = [
            str(resp[key])
            for key in ("stdout", "stderr", "content", "output", "text")
            if resp.get(key)
        ]
        if parts:
            return "\n".join(parts)
        return json.dumps(resp, ensure_ascii=False)
    return str(resp)


def archive_large_output(text: str, archive_dir: Path | str | None = None) -> str:
    """Write *text* to a content-addressed archive file and return its handle.

    The handle is ``ccr-<sha256(text)[:12]>`` so identical content always maps
    to the same file (idempotent, dedupes naturally). This is the cache half
    of reversible compression; ``context_retrieve.py`` reads it back.
    """
    if archive_dir is None:
        archive_dir = Path.cwd() / ARCHIVE_SUBDIR
    archive_dir = Path(archive_dir)
    digest = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
    handle = f"ccr-{digest[:CCR_HANDLE_HEX_LEN]}"
    archive_dir.mkdir(parents=True, exist_ok=True)
    target = archive_dir / f"{handle}.txt"
    # Atomic write: two concurrent writers of identical content each rename
    # their own complete temp file, so a reader only ever sees a whole file.
    # errors="replace" mirrors the hash above: a lone surrogate (e.g. from
    # os.fsdecode of a non-UTF-8 filename) must not raise UnicodeEncodeError,
    # which is a ValueError and would escape the OSError fail-open guard. It
    # also keeps the file content consistent with its content-addressed handle.
    write_atomic(target, text.encode("utf-8", "replace"))
    return handle


def build_handle_note(text: str, handle: str) -> str:
    """Name the archive of an output that stays whole in context.

    A head/tail digest here repeated up to 4,000 characters of a result the
    model already holds. It added tokens to the turn and was gone after
    ``/clear``. Only the handle outlives the turn, and the note carries just
    the handle, the size, and the retrieve command. It calls the archive
    verbatim because naming the authoritative output recovered accuracy for
    GPT models that otherwise answered from their own notes (arXiv
    2610.26836).
    """
    retrieve_cmd = f"python3 {shlex.quote(str(RETRIEVE_SCRIPT))} {handle}"
    # Characters, not bytes: len(text) counts characters.
    return (
        f"CCR: the output above ({len(text.splitlines())} lines, "
        f"{len(text):,} chars) is archived verbatim as {handle}. After /clear "
        f"or in a handoff, read it with: {retrieve_cmd} "
        "[--grep PATTERN | --head N | --tail N | --lines A:B]"
    )


def _count_tool_result_bytes(content: Any) -> int:
    """Count bytes of tool_result content blocks in an entry's content field.

    Handles the three shapes Claude Code emits:
    - list of blocks where a block has type=tool_result with str content,
    - list of blocks where tool_result content is itself a list of items
      (each item a dict with .text or a bare str).
    """
    if not isinstance(content, list):
        return 0

    total = 0
    for block in content:
        if not (isinstance(block, dict) and block.get("type") == "tool_result"):
            continue
        result_content = block.get("content", "")
        if isinstance(result_content, str):
            total += len(result_content)
        elif isinstance(result_content, list):
            for item in result_content:
                if isinstance(item, dict):
                    total += len(item.get("text", ""))
                elif isinstance(item, str):
                    total += len(item)
    return total


def get_session_output_size(session_file: Path, max_bytes: int = 512_000) -> int:
    """Calculate total size of tool outputs in the recent end of a session.

    Reads at most the last *max_bytes* of the file to stay within the hook
    timeout budget. The tail is what matters: earlier outputs are the ones
    compaction already dropped. Claude Code writes each row's blocks under
    ``message.content``.
    """
    total_size = 0

    try:
        with open(session_file, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            start = max(0, size - max_bytes)
            f.seek(start)
            data = f.read().decode("utf-8", errors="replace")
    except OSError as e:
        logger.warning("Could not read session file: %s", e)
        return 0

    lines = data.splitlines()
    if start > 0 and lines:
        lines = lines[1:]  # the first line was cut by the seek
    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            entry = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if not isinstance(entry, dict):
            continue
        message = entry.get("message")
        if isinstance(message, dict):
            total_size += _count_tool_result_bytes(message.get("content", ""))

    return total_size


def assess_output_bloat(
    session_file: Path, threshold: int = BLOAT_WARNING_THRESHOLD
) -> dict[str, Any]:
    """Assess tool output bloat and return severity level.

    Args:
        session_file: Path to the session file.
        threshold: Critical threshold in bytes (warning at 80%).

    Returns:
        Dictionary with severity, bytes_accumulated, and recommendations.

    """
    output_size = get_session_output_size(session_file)
    warning_threshold = int(threshold * 0.8)

    if output_size >= threshold:
        return {
            "severity": "critical",
            "bytes_accumulated": output_size,
            "threshold": threshold,
            "recommendations": [
                "Run /clear to reset context immediately",
                "Consider spawning a subagent for remaining work",
                "Archive recent outputs to external files",
            ],
        }
    elif output_size >= warning_threshold:
        return {
            "severity": "warning",
            "bytes_accumulated": output_size,
            "threshold": threshold,
            "recommendations": [
                "Monitor context growth",
                "Consider summarizing recent tool outputs",
                "Use /clear before starting new major task phase",
            ],
        }

    return {
        "severity": "ok",
        "bytes_accumulated": output_size,
        "threshold": threshold,
        "recommendations": [],
    }


def format_hook_output(assessment: dict[str, Any]) -> dict[str, Any]:
    """Format assessment as hook-compatible output.

    Args:
        assessment: The bloat assessment result.

    Returns:
        Dictionary suitable for hook JSON output.

    """
    kb_accumulated = assessment["bytes_accumulated"] / 1024
    kb_threshold = assessment["threshold"] / 1024
    return {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": (
                f"Tool output bloat: {kb_accumulated:.1f}KB accumulated "
                f"(threshold: {kb_threshold:.1f}KB)\n"
                f"Severity: {assessment['severity'].upper()}\n"
                + "\n".join(f"- {rec}" for rec in assessment["recommendations"])
            ),
        }
    }


def _persisted_by_claude_code(hook_input: dict[str, Any]) -> bool:
    """Return True when Claude Code already saved this result to a file.

    Past its inline limit Claude Code keeps the whole Bash output on disk and
    shows the model a preview and the path. The hook then sees only the
    first 30,000 chars (the read-back window), so an archive would be a
    truncated copy of a complete file (measured on CLI 2.1.328).
    """
    response = hook_input.get("tool_response")
    return isinstance(response, dict) and bool(response.get("persistedOutputPath"))


def _already_on_disk(hook_input: dict[str, Any]) -> bool:
    """Return True when the full output can be had again without an archive.

    A Read result is the file it read, and the file is still there to read
    after /clear. A Bash result past Claude Code's inline limit is saved
    whole by Claude Code itself.
    """
    return hook_input.get("tool_name") == "Read" or _persisted_by_claude_code(
        hook_input
    )


_SEVERITY_BAND = {"ok": 0, "warning": 1, "critical": 2}

# A Bash command whose last statement prints one file: `cat FILE` or
# `sed -n A,Bp FILE`. Anything after it (a pipe, a second file) is not a
# plain dump, so the patterns are anchored at both ends.
_CAT_ONE = re.compile(r"^cat\s+(?P<path>[^\s|;&<>*]+)$")
_SED_RANGE = re.compile(
    r"^sed\s+-n\s+'?(?P<start>\d+),(?P<end>\d+)p'?\s+(?P<path>[^\s|;&<>*]+)$"
)
# Ranges and outputs at or under these sizes are targeted reads, not dumps.
_DUMP_RANGE_LINES = 60
_DUMP_OUTPUT_LINES = 80


def file_dump_hint(hook_input: dict[str, Any], output_text: str) -> str | None:
    """Return a one-time pointer to Read when Bash dumped a whole file.

    Session 9c69433b read files through ``sed -n 1,130p`` and ``cat`` and
    used Read three times in 585 calls. Each dump stayed in the prefix that
    every later turn re-read. The hint is given once per file per session.
    """
    session_id = hook_input.get("session_id")
    if hook_input.get("tool_name") != "Bash" or not session_id:
        return None
    if output_text.count("\n") <= _DUMP_OUTPUT_LINES:
        return None
    command = str((hook_input.get("tool_input") or {}).get("command", ""))
    last = re.split(r"&&|;", command)[-1].strip()
    match = _CAT_ONE.match(last) or _SED_RANGE.match(last)
    if not match:
        return None
    groups = match.groupdict()
    if (
        "start" in groups
        and int(groups["end"]) - int(groups["start"]) <= _DUMP_RANGE_LINES
    ):
        return None
    path = groups["path"]
    if not announce_on_rise("file-dump", f"{session_id}:{path}", 1):
        return None
    return (
        f"Shell dump of {path}. For later views of this file, Read with "
        "offset and limit returns only the lines asked for, and Edit replaces "
        "exact text without printing the file."
    )


def main() -> int:
    """Execute PostToolUse hook entry point."""
    # Read hook input from stdin
    try:
        hook_input = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        logger.warning("Invalid hook input JSON; treating as empty: %s", exc)
        hook_input = {}
    if not isinstance(hook_input, dict):
        hook_input = {}

    # Cursor runs Claude plugin hooks too, and writes long tool output to files
    # itself (cursor.com/blog/dynamic-context-discovery). An archive there
    # would copy output Cursor already offloads.
    if "cursor_version" in hook_input:
        return 0

    # Only process Bash, Read, Grep tools (verbose output tools)
    tool_name = hook_input.get("tool_name", "")
    if tool_name not in ("Bash", "Read", "Grep"):
        return 0

    context_blocks: list[str] = []

    # CCR: archive this single oversized output so the original is retrievable
    # on demand (survives /clear and continuation-agent handoffs). The hook
    # leaves the result in context and adds only the handle.
    output_text = extract_tool_response_text(hook_input)
    dump_hint = file_dump_hint(hook_input, output_text)
    if dump_hint:
        context_blocks.append(dump_hint)
    if should_archive(output_text) and not _already_on_disk(hook_input):
        try:
            handle = archive_large_output(output_text)
            context_blocks.append(build_handle_note(output_text, handle))
            # Opportunistic retention sweep so archives do not grow unbounded
            # across sessions and /clears. Probabilistic to keep the directory
            # scan off the hot path. Over a session's many large outputs it
            # runs often enough to bound disk use.
            if random.random() < CCR_CLEANUP_PROBABILITY:  # noqa: S311 - sampling gate, not crypto
                context_archive_cleanup(Path.cwd() / ARCHIVE_SUBDIR)
        except (OSError, UnicodeError) as exc:
            # fail-open: never break the host turn on an archive error. The
            # write uses errors="replace" so UnicodeError should not fire, but
            # it is caught here too as a belt-and-suspenders net (it is a
            # ValueError, not an OSError, so the narrow catch missed it).
            logger.warning("CCR archive failed: %s", exc)

    # Cumulative bloat warning, once per upward crossing for the session.
    # The measured tail stays above the threshold once it gets there, so an
    # unconditional warning repeated on every later Bash, Read and Grep.
    # A subagent's payload names the parent's transcript, so the bloat it
    # would measure, and the band it would spend, are the parent's.
    in_subagent = bool(hook_input.get("agent_id"))
    session_file = (
        None if in_subagent else resolve_session_file(hook_input.get("transcript_path"))
    )
    if session_file:
        assessment = assess_output_bloat(session_file)
        if announce_on_rise(
            "tool-output", str(session_file), _SEVERITY_BAND[assessment["severity"]]
        ):
            context_blocks.append(
                format_hook_output(assessment)["hookSpecificOutput"][
                    "additionalContext"
                ]
            )
    else:
        logger.debug("No session file found")

    if context_blocks:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PostToolUse",
                        "additionalContext": "\n\n".join(context_blocks),
                    }
                }
            )
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
