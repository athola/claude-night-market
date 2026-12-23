#!/usr/bin/env python3
"""Context warning hook for three-tier MECW alerts with auto-clear support.

This hook implements the three-tier context warning system:
- WARNING at 40% context usage
- CRITICAL at 50% context usage
- EMERGENCY at 80% context usage (triggers auto-clear workflow)

The hook is triggered on PreToolUse events to monitor context pressure
and provide proactive optimization guidance. It speaks only when usage
rises into a higher band than it last announced for the session, so the
same alert is not repeated on every tool call. At EMERGENCY level, it
recommends invoking the clear-context skill for automatic continuation.

A transcript estimate is capped at WARNING, because the estimate
over-counts. CRITICAL and EMERGENCY need a measured value: the
CLAUDE_CONTEXT_USAGE override or a usage figure in the hook input.

Environment variables:
- CLAUDE_CONTEXT_USAGE: Optional override, context usage as float 0-1.
  Claude Code does not set it (https://code.claude.com/docs/en/env-vars),
  so without it the hook estimates from the session transcript.
- CONSERVE_EMERGENCY_THRESHOLD: Override default 80% emergency threshold
- CONSERVE_SESSION_STATE_PATH: Override default .claude/session-state.md
- CONSERVE_CONTEXT_ESTIMATION: Enable fallback estimation (default: 1)
- CONSERVE_STATE_DIR: Directory for the estimate cache and band state
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from shared.band_state import announce_on_rise, open_private, state_dir
from shared.content_blocks import block_text
from shared.session_file import (
    claude_config_dir,
    current_session_id,
    payload_transcript,
    project_dir_name,  # noqa: E402 - hook script must inject sys.path before importing sibling shared/ module
)

logger = logging.getLogger(__name__)

# Threshold constants for three-tier MECW warnings
WARNING_THRESHOLD = 0.40
CRITICAL_THRESHOLD = 0.50
_DEFAULT_EMERGENCY_THRESHOLD = 0.80


def _emergency_threshold() -> float:
    """Read CONSERVE_EMERGENCY_THRESHOLD, keeping it above the critical band.

    The hook runs before every tool call, so a typo in the environment
    must cost the override, not raise on each call.
    """
    raw = os.environ.get("CONSERVE_EMERGENCY_THRESHOLD")
    if raw is None:
        return _DEFAULT_EMERGENCY_THRESHOLD
    try:
        value = float(raw)
    except ValueError:
        value = float("nan")
    if CRITICAL_THRESHOLD < value <= 1.0:
        return value
    logger.warning(
        "Ignoring CONSERVE_EMERGENCY_THRESHOLD=%r: expected a number in (%s, 1]",
        raw,
        CRITICAL_THRESHOLD,
    )
    return _DEFAULT_EMERGENCY_THRESHOLD


EMERGENCY_THRESHOLD = _emergency_threshold()

# Staleness threshold: ignore session files older than this (seconds)
STALE_SESSION_SECONDS = 60

# Maximum bytes to read from the tail of a JSONL session file.
# 4MB ≈ one full 1M-token context window at ~4 chars/token.
# Reading beyond this risks counting auto-compressed history.
_TAIL_BYTES = 4_000_000

# Token budget assumptions used by the fallback context estimator.
_CONTEXT_WINDOW_TOKENS = 1_000_000
_TOKENS_PER_TURN = 600
_TOKENS_PER_TOOL_RESULT = 150


class ContextSeverity(Enum):
    """Severity levels for context usage alerts."""

    OK = "ok"
    WARNING = "warning"
    CRITICAL = "critical"
    EMERGENCY = "emergency"


@dataclass
class ContextAlert:
    """Represents a context usage alert with severity and recommendations."""

    severity: ContextSeverity
    usage_percent: float
    message: str
    recommendations: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Convert alert to dictionary for JSON serialization."""
        return {
            "severity": self.severity.value,
            "usage_percent": round(self.usage_percent * 100, 1),
            "message": self.message,
            "recommendations": self.recommendations,
        }


def assess_context_usage(usage: float) -> ContextAlert:
    """Assess context usage and return appropriate alert.

    Args:
        usage: Current context usage as a float between 0 and 1.

    Returns:
        ContextAlert with severity, message, and recommendations.

    Raises:
        ValueError: If usage is not in the valid 0-1 range.

    """
    if not 0.0 <= usage <= 1.0:
        raise ValueError(f"context_usage must be between 0 and 1, got {usage}")

    # EMERGENCY level - auto-clear workflow required
    if usage >= EMERGENCY_THRESHOLD:
        return ContextAlert(
            severity=ContextSeverity.EMERGENCY,
            usage_percent=usage,
            message=(
                f"EMERGENCY: Context at {usage * 100:.1f}%. "
                "Invoke Skill(conserve:clear-context) to delegate to "
                "a continuation agent."
            ),
            recommendations=[
                "Invoke Skill(conserve:clear-context) immediately",
                "Save session state and spawn continuation agent",
                "Do NOT stop working - delegate remaining tasks",
                "Continuation agent will resume with fresh context",
            ],
        )
    # CRITICAL level - immediate optimization needed
    elif usage >= CRITICAL_THRESHOLD:
        return ContextAlert(
            severity=ContextSeverity.CRITICAL,
            usage_percent=usage,
            message=(
                f"CRITICAL: Context at {usage * 100:.1f}% - "
                "Immediate optimization required!"
            ),
            recommendations=[
                "Summarize completed work immediately",
                "Delegate remaining tasks to subagents",
                "Prepare for clear-context workflow if usage continues to grow",
            ],
        )
    # WARNING level - plan optimization
    elif usage >= WARNING_THRESHOLD:
        return ContextAlert(
            severity=ContextSeverity.WARNING,
            usage_percent=usage,
            message=f"WARNING: Context at {usage * 100:.1f}% - Plan optimization soon",
            recommendations=[
                "Monitor context growth rate",
                "Prepare optimization strategy",
                "Invoke Skill(conserve:context-optimization) if needed",
            ],
        )
    # OK level - no action needed
    return ContextAlert(
        severity=ContextSeverity.OK,
        usage_percent=usage,
        message=f"OK: Context at {usage * 100:.1f}%",
        recommendations=[],
    )


def _resolve_project_dir(cwd: Path, claude_projects: Path) -> Path | None:
    """Resolve the Claude Code project directory for the given working directory.

    Claude Code names project directories by replacing path separators with
    dashes.  For example, ``/home/user/project`` becomes
    ``-home-user-project``.

    Returns:
        The resolved project directory Path, or None if not found.

    """
    project_dir = claude_projects / project_dir_name(cwd)
    if project_dir.exists():
        return project_dir

    return None


def _find_current_session(jsonl_files: list[Path]) -> Path | None:
    """Find the active session file from a list of JSONL candidates.

    Returns:
        The session file Path, or None if no active session found.

    """
    session_id = current_session_id()
    if session_id:
        for f in jsonl_files:
            if f.stem == session_id:
                return f

    # Fallback: most recently modified file, but only if modified
    # within STALE_SESSION_SECONDS (likely the active session).
    candidates = sorted(jsonl_files, key=lambda f: f.stat().st_mtime, reverse=True)
    newest = candidates[0]
    age_seconds = time.time() - newest.stat().st_mtime
    if age_seconds > STALE_SESSION_SECONDS:
        return None
    return newest


def _resolve_session_file(transcript_path: object = None) -> Path | None:
    """Find the active JSONL session file, preferring the payload's.

    Returns:
        Path to the session file, or None if not found.

    """
    given = payload_transcript(transcript_path)
    if given is not None:
        return given
    claude_projects = claude_config_dir() / "projects"
    if not claude_projects.exists():
        return None

    project_dir = _resolve_project_dir(Path.cwd(), claude_projects)
    if project_dir is None:
        return None

    jsonl_files = list(project_dir.glob("*.jsonl"))
    if not jsonl_files:
        return None

    return _find_current_session(jsonl_files)


# The transcript estimate is reused for this long. The alert bands are
# 40%, 50% and 80% of the window, and context does not cross one inside
# half a minute, so per-call resolution buys nothing and costs a 4MB
# read on every Write, Edit, Bash, Skill and Task.
_CACHE_TTL_SECONDS = 30


def _cache_path(session_file: Path) -> Path:
    """Return the file holding the last estimate for *session_file*.

    Keyed by the transcript path, which is the one input the cached
    number is derived from: a second session, in this checkout or
    another, resolves to a different transcript and gets its own entry.
    ``CONSERVE_STATE_DIR`` overrides the base directory.
    """
    key = hashlib.sha256(str(session_file).encode()).hexdigest()[:16]
    return state_dir() / f"context-estimate-{key}.json"


# Symlink and owner checks live in shared/band_state.py (CWE-59).
_open_cache = open_private


def _read_cached_estimate(session_file: Path) -> float | None:
    """Return the cached estimate, or None if absent, stale or unreadable."""
    try:
        fd = _open_cache(_cache_path(session_file), os.O_RDONLY)
        with os.fdopen(fd, encoding="utf-8") as fh:
            payload = json.loads(fh.read())
        if time.time() - payload["at"] > _CACHE_TTL_SECONDS:
            return None
        usage = payload["usage"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return usage if isinstance(usage, float) else None


def _write_cached_estimate(session_file: Path, usage: float) -> None:
    """Record *usage* for the next call inside the window."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    try:
        fd = _open_cache(_cache_path(session_file), flags)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": time.time(), "usage": usage}))
    except OSError as e:
        # A cache we cannot write slows the hook and leaves its result correct.
        logger.debug("Could not write context estimate cache: %s", e)


def estimate_context_from_session(transcript_path: object = None) -> float | None:
    """Estimate context usage from current session's JSONL conversation data.

    This is a FAST fallback for real-time hooks when CLAUDE_CONTEXT_USAGE
    is not available. Estimates from **recent** conversation entries only.
    JSONL files contain the full conversation history
    including auto-compressed messages that are no longer in the context
    window.

    Note: For more precise context reading in batch/headless scenarios,
    use the CLI method instead:
        claude -p "/context" --verbose --output-format json
    See: plugins/conserve/commands/optimize-context.md

    Returns:
        Estimated context usage as float 0-1, or None if cannot estimate.

    """
    if os.environ.get("CONSERVE_CONTEXT_ESTIMATION", "1") == "0":
        return None

    try:
        current_session = _resolve_session_file(transcript_path)
        if current_session is None:
            return None

        cached = _read_cached_estimate(current_session)
        if cached is not None:
            return cached

        usage = _estimate_from_recent_turns(current_session)
        if usage is not None:
            _write_cached_estimate(current_session, usage)
        logger.debug(
            "Estimated context from %s: %.1f%%",
            current_session.name,
            (usage or 0) * 100,
        )
        return usage

    except OSError as e:
        logger.debug("Could not estimate context from session files: %s", e)
        return None


def _count_content(message_content: object) -> tuple[int, int]:
    """Count chars and tool results from a message content field.

    Returns:
        (content_chars, tool_result_count)

    """
    chars = 0
    tool_results = 0
    if isinstance(message_content, list):
        for block in message_content:
            if isinstance(block, dict):
                if block.get("type") == "tool_result":
                    tool_results += 1
                chars += len(block_text(block))
            elif isinstance(block, str):
                chars += len(block)
    elif isinstance(message_content, str):
        chars += len(message_content)
    return chars, tool_results


def _estimate_from_recent_turns(session_file: Path) -> float | None:
    """Estimate context usage from recent conversation turns only.

    JSONL files contain the FULL conversation history, including messages
    that Claude Code has auto-compressed out of the active context window.
    Reading the entire file vastly over-estimates actual context usage.

    This function reads only the tail of the file (last ``_TAIL_BYTES``)
    and counts turns + content size within that window.  The result is a
    conservative estimate that avoids false EMERGENCY alerts from large
    history files.

    Returns:
        Estimated context usage as float 0-1, or None on read failure.

    """
    context_window_tokens = _CONTEXT_WINDOW_TOKENS
    tokens_per_turn = _TOKENS_PER_TURN
    tokens_per_tool_result = _TOKENS_PER_TOOL_RESULT

    try:
        file_size = session_file.stat().st_size

        # Read only the tail of the file: recent conversation is at the end.
        # 4MB ≈ 1M tokens at ~4 chars/token, which is one full context
        # window.  Reading more than this means we're counting compressed
        # history that is no longer in the context.
        tail_bytes = _TAIL_BYTES
        with open(session_file, encoding="utf-8", errors="replace") as fh:
            if file_size > tail_bytes:
                fh.seek(file_size - tail_bytes)
                # Skip partial first line after seeking
                fh.readline()
            content = fh.read()
    except OSError:
        return None

    turn_count = 0
    tool_result_count = 0
    content_chars = 0

    for raw_line in content.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            entry = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if not isinstance(entry, dict):
            continue

        # Claude Code nests a row's role and blocks under ``message``.
        message = entry.get("message")
        if not isinstance(message, dict):
            continue
        if message.get("role") in ("user", "assistant"):
            turn_count += 1

        message_content = message.get("content", [])
        chars, tool_results = _count_content(message_content)
        content_chars += chars
        tool_result_count += tool_results

    # Estimate tokens from turn structure
    turn_tokens = (
        turn_count * tokens_per_turn + tool_result_count * tokens_per_tool_result
    )
    # Estimate tokens from actual content (text only, not JSON keys)
    content_tokens = content_chars // 4
    # Use the higher of structural vs content estimates
    estimated_tokens = max(turn_tokens, content_tokens)

    return min(estimated_tokens / context_window_tokens, 0.95)


def get_context_usage_from_env(
    transcript_path: object = None,
) -> tuple[float | None, bool]:
    """Attempt to get current context usage from environment.

    Returns:
        Tuple of (context usage as float 0-1 or None, is_estimated flag).
        When the value comes from CLAUDE_CONTEXT_USAGE env var, is_estimated
        is False. When it comes from the JSONL fallback estimation,
        is_estimated is True.

    """
    # An optional override: Claude Code does not set this variable.
    usage_str = os.environ.get("CLAUDE_CONTEXT_USAGE")
    if usage_str:
        try:
            return float(usage_str), False
        except ValueError:
            logger.warning(
                "Invalid CLAUDE_CONTEXT_USAGE value: %r (expected float)", usage_str
            )

    # Fallback: estimate from session file size
    estimated = estimate_context_from_session(transcript_path)
    return estimated, True


_BAND_RANK = {
    ContextSeverity.OK: 0,
    ContextSeverity.WARNING: 1,
    ContextSeverity.CRITICAL: 2,
    ContextSeverity.EMERGENCY: 3,
}


def _session_key(hook_input: dict[str, Any]) -> str | None:
    """Return what identifies this session, or None when the payload lacks it."""
    for field in ("session_id", "transcript_path"):
        value = hook_input.get(field)
        if isinstance(value, str) and value:
            return value
    return None


def format_hook_output(alert: ContextAlert) -> dict[str, Any]:
    """Format alert as hook-compatible output.

    Args:
        alert: The ContextAlert to format.

    Returns:
        Dictionary suitable for hook JSON output.

    """
    output = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "contextWarning": alert.to_dict(),
        }
    }

    # Add additionalContext for non-OK levels (overwritten for EMERGENCY in main())
    if alert.severity != ContextSeverity.OK:
        output["hookSpecificOutput"]["additionalContext"] = (
            f"{alert.message}\n\nRecommendations:\n"
            + "\n".join(f"- {rec}" for rec in alert.recommendations)
        )

    return output


def _payload_usage(value: object) -> float | None:
    """Read the payload's context_usage as a number, or None when it is not one."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        if value is not None:
            logger.warning("Ignoring non-numeric context_usage: %r", value)
        return None
    try:
        return float(value)
    except ValueError:
        logger.warning("Ignoring non-numeric context_usage: %r", value)
        return None


def main() -> int:
    """Execute hook entry point.

    Returns:
        Exit code (0 for success).

    """
    # Read hook input from stdin
    try:
        hook_input = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        logger.warning("Failed to parse hook input as JSON: %s", e)
        hook_input = {}
    if not isinstance(hook_input, dict):
        hook_input = {}

    # Cursor runs Claude plugin hooks too, and its transcripts carry no
    # usage data, so there is nothing to measure. tool_output_summarizer
    # makes the same exit on the same key.
    if "cursor_version" in hook_input:
        return 0

    # A subagent's payload carries the parent's session_id and
    # transcript_path (measured on Claude Code 2.1.347), so what this hook
    # would measure is the parent's context, and announcing it would spend
    # the parent's band on a reader whose window it does not describe.
    if hook_input.get("agent_id"):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse"}}))
        return 0

    # Get context usage - try environment first, then hook input
    usage, is_estimated = get_context_usage_from_env(hook_input.get("transcript_path"))

    if usage is None:
        # Try to extract from hook input if provided
        usage = _payload_usage(hook_input.get("context_usage"))
        is_estimated = False  # hook input is treated as reliable

    if usage is None:
        # No context usage available, output empty response
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse"}}))
        return 0

    # Assess context and generate alert
    try:
        alert = assess_context_usage(usage)
    except ValueError as e:
        logger.warning("Invalid context usage value: %s", e)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse"}}))
        return 0

    # When usage comes from JSONL estimation (not the reliable env var),
    # cap severity at WARNING to avoid false EMERGENCY/CRITICAL alerts.
    # The estimation heuristic over-counts because JSONL includes JSON
    # structure, metadata, and tool outputs that inflate the char count.
    if is_estimated and alert.severity in (
        ContextSeverity.CRITICAL,
        ContextSeverity.EMERGENCY,
    ):
        alert = ContextAlert(
            severity=ContextSeverity.WARNING,
            usage_percent=alert.usage_percent,
            message=(
                f"WARNING: Context estimated at {alert.usage_percent * 100:.1f}% "
                "(from session file, may be inaccurate)"
            ),
            recommendations=[
                "Context usage is estimated from session file size",
                "Actual usage may be lower than reported",
                "Monitor context growth rate",
                "Invoke Skill(conserve:context-optimization) if needed",
            ],
        )

    # Speak once per upward band crossing. The hook runs before every
    # Write, Edit, Bash, Skill and Task, and context above 40% stays above
    # it, so an unconditional alert repeated the same text on every call.
    # A drop (compaction, /clear) re-arms the band silently.
    rose = announce_on_rise(
        "context", _session_key(hook_input), _BAND_RANK[alert.severity]
    )
    if not rose:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse"}}))
    else:
        output = format_hook_output(alert)
        # For EMERGENCY level, provide clear guidance (not imperative commands)
        if alert.severity == ContextSeverity.EMERGENCY:
            output["hookSpecificOutput"]["additionalContext"] = (
                f"EMERGENCY: Context at {alert.usage_percent * 100:.1f}%. "
                "Invoke Skill(conserve:clear-context) to hand off to a "
                "continuation agent:\n"
                "- Save session state to .claude/session-state.md\n"
                "- Spawn a continuation agent with fresh context\n"
                "- The continuation agent will resume all remaining work\n"
                "- Do NOT simply stop or wrap up - DELEGATE via continuation"
            )
        print(json.dumps(output))

    return 0


if __name__ == "__main__":
    sys.exit(main())
