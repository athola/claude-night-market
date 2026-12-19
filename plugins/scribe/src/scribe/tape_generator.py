"""VHS tape generator for session replays.

Converts parsed session turns into VHS .tape files with
Type/Sleep/Enter commands and configurable timing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scribe.session_parser import Turn

from scribe.session_parser import (
    AssistantTurn,
    ThinkingTurn,
    ToolResult,
    ToolUse,
    UserTurn,
)

# --- Constants ---

SUPPORTED_FORMATS: set[str] = {"gif", "mp4", "webm"}

_MIN_SPEED = 0.01


# --- Configuration ---


@dataclass
class TapeConfig:
    """Configuration for tape generation."""

    output_path: str = "session-replay.gif"
    theme: str = "Dracula"
    width: int = 960
    height: int = 540
    font_size: int = 16
    speed: float = 1.0
    max_duration: float | None = None
    output_format: str | None = None

    def __post_init__(self) -> None:
        # `not (x > 0)` rejects NaN, which passes `x <= 0`.
        if self.max_duration is not None and not self.max_duration > 0:
            raise ValueError(
                f"max_duration must be positive or None, got {self.max_duration}"
            )
        if self.width < 1 or self.height < 1:
            raise ValueError(
                f"width and height must be positive, got width={self.width}, "
                f"height={self.height}"
            )
        if not self.speed > 0:
            raise ValueError(
                f"Speed must be positive, got {self.speed}. "
                f"Minimum allowed value is {_MIN_SPEED}."
            )
        _resolve_output_path(self)


# --- String escaping ---


def _sanitize_theme(theme: str) -> str:
    """Sanitize a VHS theme name to safe characters.

    Allows alphanumeric, hyphens, underscores, and spaces
    (VHS built-in themes like "Catppuccin Mocha" use spaces).
    Raises ValueError if the theme name contains unsafe characters.
    """
    if not re.fullmatch(r"[A-Za-z0-9 _-]+", theme):
        msg = (
            f"Invalid theme name: '{theme}'. "
            "Theme names may only contain alphanumeric characters, "
            "hyphens, underscores, and spaces."
        )
        raise ValueError(msg)
    return theme


# Shapes of credentials a transcript can carry, replaced before anything is
# typed into the recording. Every Type line passes through _type_lines.
_SECRET_RES = (
    (re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}"), "[redacted]"),
    (
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|\bgithub_pat_\w{20,}"),
        "[redacted]",
    ),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), "[redacted]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[redacted]"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"), "[redacted]"),
    (
        # The keyword ends the name, after any prefix: DB_PASSWORD,
        # GITHUB_TOKEN. A match starts only at a word start, so a run of
        # underscores is scanned once, not once per underscore. A prefix
        # stays allowed (PGPASSWORD, dbpass), so the English words ending
        # in "pass" are excluded by name rather than by requiring a
        # separator, which would let those secrets through.
        re.compile(
            r"(?i)(?<!\w)(\w*?(?:(?<!by)(?<!com)(?<!sur)(?<!over)(?<!under)"
            r"(?<!tres)pass(?:word|wd|phrase)?|secret|token"
            r"|(?:api|access|private|secret)[_-]?key))(\s*[:=]\s*)\S+"
        ),
        r"\1\2[redacted]",
    ),
)


def redact(text: str) -> str:
    """Remove credentials and the home directory from recorded text.

    A replay GIF is shared, and the transcript it types holds whatever the
    session saw: keys, tokens, and paths naming the user's account.
    """
    for pattern, replacement in _SECRET_RES:
        text = pattern.sub(replacement, text)
    home = str(Path.home())
    if home in ("", "/"):
        return text
    # Only a whole path component: a home of /Users/al must leave /Users/alex.
    return re.sub(re.escape(home) + r"(?![\w-]|\.\w)", "~", text)


_VHS_DELIMITERS = ('"', "'", "`")


def _literal(text: str) -> str:
    """Wrap *text* in the first VHS delimiter it does not contain.

    Raises:
        ValueError: If *text* holds every delimiter, so no literal fits.
    """
    for quote in _VHS_DELIMITERS:
        if quote not in text:
            return f"{quote}{text}{quote}"
    msg = f"text holds every VHS quote character: {text!r}"
    raise ValueError(msg)


def vhs_literals(text: str) -> list[str]:
    """Return VHS string literals that, typed in order, produce *text*.

    VHS has no escape sequences: a backslash is typed as itself and a
    string ends at the next copy of its opening delimiter. Each piece is
    therefore wrapped in a delimiter it does not contain, and text that
    holds all three delimiters is cut where a piece would need a fourth.
    Characters that are not printable, tab included, become spaces. No
    redaction happens here.
    """
    # A bare CR, a form feed or a Unicode line separator ends the tape
    # line as surely as a newline, so the rest would parse as directives.
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    pieces: list[str] = []
    start = 0
    seen: set[str] = set()
    for index, char in enumerate(text):
        if char in _VHS_DELIMITERS:
            seen.add(char)
            if len(seen) == len(_VHS_DELIMITERS):
                pieces.append(_literal(text[start:index]))
                start, seen = index, {char}
    pieces.append(_literal(text[start:]))
    return pieces


def _type_lines(type_ms: int, text: str) -> list[str]:
    """Return the Type directives that type *text* after redaction."""
    return [f"Type@{type_ms}ms {piece}" for piece in vhs_literals(redact(text))]


# --- Timing helpers ---


def _scale_ms(base_ms: float, speed: float) -> int:
    """Scale a duration in ms by the speed multiplier.

    Speed 2.0 halves durations. Speed 0.5 doubles them. A speed below
    0.01 is clamped to 0.01. TapeConfig has already refused a speed
    that is not positive.
    """
    return max(1, round(base_ms / max(speed, _MIN_SPEED)))


# --- Tape generation ---


def _resolve_output_path(config: TapeConfig) -> str:
    """Resolve the output path, applying format override and validation.

    If output_format is set, replaces the extension in output_path.
    Validates the resulting format is in SUPPORTED_FORMATS. TapeConfig
    calls it on construction, so a bad format fails before any render.

    Raises:
        ValueError: If the resolved format is not supported.
    """
    if any(ord(char) < 32 or ord(char) == 127 for char in config.output_path):
        # A newline here would start a new tape directive.
        msg = f"Output path contains a control character: {config.output_path!r}"
        raise ValueError(msg)
    path = PurePosixPath(config.output_path)

    if config.output_format is not None:
        fmt = config.output_format.lower().lstrip(".")
        if fmt not in SUPPORTED_FORMATS:
            msg = (
                f"Unsupported output format: '{fmt}'. "
                f"Supported formats: {sorted(SUPPORTED_FORMATS)}"
            )
            raise ValueError(msg)
        return str(path.with_suffix(f".{fmt}"))

    # Derive format from extension
    ext = path.suffix.lower().lstrip(".")
    if ext not in SUPPORTED_FORMATS:
        msg = f"Unsupported output format: '{ext}'. Supported formats: {sorted(SUPPORTED_FORMATS)}"
        raise ValueError(msg)
    return config.output_path


def generate_tape(turns: list[Turn], config: TapeConfig) -> str:
    """Generate a VHS tape string from parsed turns.

    Args:
        turns: List of Turn objects from parse_session.
        config: Tape configuration.

    Returns:
        Complete VHS tape file content as a string.
    """
    lines: list[str] = []

    # Resolve output path and validate format
    output_path = _resolve_output_path(config)

    # Header
    # Quoted: VHS rejects an unquoted absolute path, and a space splits one.
    # VHS writes ``~`` in a path to a literal ./~/ directory: no redaction.
    lines.append(f"Output {_literal(output_path)}")
    lines.append("")
    lines.append(f"Set Width {config.width}")
    lines.append(f"Set Height {config.height}")
    lines.append(f"Set FontSize {config.font_size}")
    lines.append(f'Set Theme "{_sanitize_theme(config.theme)}"')
    lines.append("")
    # Every transcript line is typed and then Enter is pressed in VHS's live
    # shell, and transcripts carry fetched web and issue text. A reader that
    # discards its input takes those lines instead of the shell.
    lines.append("Hide")
    lines.append('Type "cat > /dev/null"')
    lines.append("Enter")
    lines.append("Show")
    lines.append("")

    # Duration tracking
    elapsed_ms: float = 0.0
    max_ms = config.max_duration * 1000 if config.max_duration is not None else None
    turns_rendered = 0
    total_turns = len(turns)

    for i, turn in enumerate(turns):
        # Check duration budget before rendering
        if max_ms is not None and turns_rendered > 0 and elapsed_ms >= max_ms:
            remaining = total_turns - i
            if remaining > 0:
                msg = f"... ({remaining} more turns)"
                _type_ms = _scale_ms(100, config.speed)
                lines.extend(_type_lines(_type_ms, msg))
                lines.append("Enter")
            break

        # Pause between turns (not before the first one)
        if i > 0:
            pause_ms = _scale_ms(1500, config.speed)
            lines.append(f"Sleep {pause_ms}ms")
            elapsed_ms += pause_ms
            lines.append("")

        # Render the turn
        turn_ms = _render_turn(lines, turn, config)
        elapsed_ms += turn_ms
        turns_rendered += 1

    # Final hold
    lines.append("")
    final_ms = _scale_ms(3000, config.speed)
    lines.append(f"Sleep {final_ms}ms")

    return "\n".join(lines) + "\n"


def _render_turn(lines: list[str], turn: Turn, config: TapeConfig) -> float:
    """Render a single turn into tape lines. Returns duration in ms."""
    if isinstance(turn, UserTurn):
        return _render_user_turn(lines, turn, config)
    if isinstance(turn, AssistantTurn):
        return _render_assistant_turn(lines, turn, config)
    if isinstance(turn, ToolUse):
        return _render_tool_use(lines, turn, config)
    if isinstance(turn, ToolResult):
        return _render_tool_result(lines, turn, config)
    if isinstance(turn, ThinkingTurn):
        return _render_thinking_turn(lines, turn, config)
    return 0.0


def _render_multiline_text(
    lines: list[str],
    text: str,
    prefixes: tuple[str, str],
    base_ms: float,
    speed: float,
) -> float:
    """Type ``text`` one line at a time and return the duration in ms.

    ``prefixes`` is (first line, every later line). Each line costs its
    length times the scaled per-character delay, plus 50ms for the Enter.
    """
    type_ms = _scale_ms(base_ms, speed)
    elapsed = 0.0
    for j, text_line in enumerate(text.split("\n")):
        full_line = f"{prefixes[0] if j == 0 else prefixes[1]}{text_line}"
        lines.extend(_type_lines(type_ms, full_line))
        lines.append("Enter")
        elapsed += len(full_line) * type_ms + _scale_ms(50, speed)
    return elapsed


def _render_user_turn(lines: list[str], turn: UserTurn, config: TapeConfig) -> float:
    """Render a user turn. Returns duration in ms."""
    return _render_multiline_text(lines, turn.text, ("$ ", ""), 30, config.speed)


def _render_assistant_turn(
    lines: list[str], turn: AssistantTurn, config: TapeConfig
) -> float:
    """Render an assistant turn. Returns duration in ms."""
    return _render_multiline_text(lines, turn.text, ("", ""), 15, config.speed)


def _render_tool_use(lines: list[str], turn: ToolUse, config: TapeConfig) -> float:
    """Render a tool use summary. Returns duration in ms."""
    type_ms = _scale_ms(100, config.speed)
    # A summary can carry a multi-line command. A raw newline inside the
    # quoted Type string ends the tape line early.
    lines.extend(_type_lines(type_ms, f"  {' '.join(turn.summary.split())}"))
    lines.append("Enter")
    return type_ms + _scale_ms(50, config.speed)


_TOOL_RESULT_MAX_LINES = 3


def _render_tool_result(
    lines: list[str], turn: ToolResult, config: TapeConfig
) -> float:
    """Render a tool result. Returns duration in ms.

    If the tool result content is short (up to 3 lines),
    a summary is included in the tape output.
    """
    type_ms = _scale_ms(100, config.speed)
    elapsed = 0.0

    lines.extend(_type_lines(type_ms, f"  [result: {turn.tool_use_id}]"))
    lines.append("Enter")
    elapsed += type_ms + _scale_ms(50, config.speed)

    # Include short tool result content as a summary
    if turn.content:
        content_lines = turn.content.strip().splitlines()
        if 0 < len(content_lines) <= _TOOL_RESULT_MAX_LINES:
            for content_line in content_lines:
                truncated = content_line[:120]
                lines.extend(_type_lines(type_ms, f"    {truncated}"))
                lines.append("Enter")
                elapsed += type_ms + _scale_ms(50, config.speed)

    return elapsed


def _render_thinking_turn(
    lines: list[str], turn: ThinkingTurn, config: TapeConfig
) -> float:
    """Render a thinking turn with [thinking] prefix at fast speed."""
    return _render_multiline_text(
        lines, turn.text, ("[thinking] ", "           "), 5, config.speed
    )
