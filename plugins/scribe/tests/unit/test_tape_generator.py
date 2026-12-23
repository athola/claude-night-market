"""Tests for tape generator.

Validates VHS tape output format, timing model, string escaping,
and duration management.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from scribe.session_parser import (
    AssistantTurn,
    ThinkingTurn,
    ToolResult,
    ToolUse,
    UserTurn,
)
from scribe.tape_generator import (
    SUPPORTED_FORMATS,
    TapeConfig,
    _sanitize_theme,
    generate_tape,
    redact,
    vhs_literals,
)


class TestTapeHeader:
    """Feature: tape file has correct header directives.

    As a VHS consumer
    I want the tape to start with Output and Set commands
    So that the terminal is configured before content plays
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_output_directive_present(self) -> None:
        """Scenario: Output directive is the first line.

        Given a tape config with output_path
        When generating a tape
        Then the first line is an Output directive
        """
        config = TapeConfig(output_path="demo.gif")
        tape = generate_tape([], config)
        lines = tape.strip().split("\n")
        assert lines[0] == 'Output "demo.gif"'

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_set_commands_present(self) -> None:
        """Scenario: Set commands configure the terminal.

        Given a tape config with default values
        When generating a tape
        Then Set Width, Height, FontSize, Theme are present
        """
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape([], config)
        assert "Set Width 960" in tape
        assert "Set Height 540" in tape
        assert "Set FontSize 16" in tape
        assert 'Set Theme "Dracula"' in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_custom_config_values(self) -> None:
        """Scenario: custom config values are reflected.

        Given a non-default config
        When generating a tape
        Then Set commands use the custom values
        """
        config = TapeConfig(
            output_path="custom.gif",
            theme="Solarized Dark",
            width=1280,
            height=720,
            font_size=20,
        )
        tape = generate_tape([], config)
        assert "Set Width 1280" in tape
        assert "Set Height 720" in tape
        assert "Set FontSize 20" in tape
        assert 'Set Theme "Solarized Dark"' in tape


class TestUserTurnRendering:
    """Feature: user turns rendered with prompt prefix.

    As a tape viewer
    I want user messages prefixed with "$ "
    So that they look like terminal input
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_user_turn_prefixed_with_dollar(self) -> None:
        """Scenario: user text gets "$ " prefix.

        Given a UserTurn
        When generating the tape
        Then the Type command includes "$ " before the text
        """
        turns = [UserTurn(text="hello")]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert '$ hello"' in tape
        # Verify the dollar prefix is present in the Type command
        assert any(
            '"$ hello"' in line for line in tape.split("\n") if line.startswith("Type")
        )

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_user_typing_speed(self) -> None:
        """Scenario: user typing speed is 30ms/char.

        Given a UserTurn
        When generating the tape
        Then the Type command uses 30ms timing (scaled)
        """
        turns = [UserTurn(text="hello")]
        config = TapeConfig(output_path="out.gif", speed=1.0)
        tape = generate_tape(turns, config)
        assert "Type@30ms" in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_user_multiline_split(self) -> None:
        """Scenario: multi-line user text produces separate Type+Enter.

        Given a UserTurn with newlines
        When generating the tape
        Then each line has its own Type+Enter pair
        """
        turns = [UserTurn(text="line one\nline two")]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert 'Type@30ms "$ line one"' in tape
        assert 'Type@30ms "line two"' in tape
        assert tape.count("Enter") >= 2


class TestAssistantTurnRendering:
    """Feature: assistant turns rendered at reading speed.

    As a tape viewer
    I want assistant responses to appear at a readable pace
    So that I can follow the conversation
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_assistant_typing_speed(self) -> None:
        """Scenario: assistant typing speed is 15ms/char.

        Given an AssistantTurn
        When generating the tape
        Then the Type command uses 15ms timing
        """
        turns = [AssistantTurn(text="response")]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert "Type@15ms" in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_assistant_multiline_split(self) -> None:
        """Scenario: multi-line assistant text is split into lines.

        Given an AssistantTurn with multiple lines
        When generating the tape
        Then each line gets its own Type+Enter pair
        """
        turns = [AssistantTurn(text="line A\nline B\nline C")]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert 'Type@15ms "line A"' in tape
        assert 'Type@15ms "line B"' in tape
        assert 'Type@15ms "line C"' in tape


class TestToolSummaryRendering:
    """Feature: tool summaries rendered with indentation.

    As a tape viewer
    I want tool calls to be indented and quick
    So that they stand out as machine actions
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_tool_indented_with_two_spaces(self) -> None:
        """Scenario: tool summary has two-space indent.

        Given a ToolUse turn
        When generating the tape
        Then the Type command text starts with "  "
        """
        turns = [ToolUse(tool_name="Read", summary="Read /file.py", input={})]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert 'Type@100ms "  Read /file.py"' in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_tool_typing_speed_flat(self) -> None:
        """Scenario: tool summary typing speed is 100ms flat.

        Given a ToolUse turn
        When generating the tape
        Then the Type command uses 100ms timing
        """
        turns = [ToolUse(tool_name="Bash", summary="Ran: ls", input={})]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert "Type@100ms" in tape


class TestTimingModel:
    """Feature: timing model with pauses and speed scaling.

    As a tape viewer
    I want natural pauses between turns and a final hold
    So that the replay has rhythm and the ending is readable
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_pause_between_turns(self) -> None:
        """Scenario: 1.5s pause between turns.

        Given two turns
        When generating the tape
        Then there is a Sleep 1500ms between them
        """
        turns = [
            UserTurn(text="hello"),
            AssistantTurn(text="hi"),
        ]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert "Sleep 1500ms" in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_final_hold(self) -> None:
        """Scenario: 3s hold at the end.

        Given any turns
        When generating the tape
        Then the last line before EOF is Sleep 3000ms
        """
        turns = [UserTurn(text="hello")]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        content_lines = [line for line in tape.strip().split("\n") if line.strip()]
        assert content_lines[-1] == "Sleep 3000ms"

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_speed_multiplier(self) -> None:
        """Scenario: speed 2.0 halves all durations.

        Given a config with speed=2.0
        When generating the tape
        Then pauses are halved (750ms instead of 1500ms)
        """
        turns = [
            UserTurn(text="hello"),
            AssistantTurn(text="hi"),
        ]
        config = TapeConfig(output_path="out.gif", speed=2.0)
        tape = generate_tape(turns, config)
        assert "Sleep 750ms" in tape
        # User typing: 30/2.0 = 15ms
        assert "Type@15ms" in tape
        # Final hold: 3000/2.0 = 1500ms
        content_lines = [line for line in tape.strip().split("\n") if line.strip()]
        assert content_lines[-1] == "Sleep 1500ms"

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_enter_after_each_type(self) -> None:
        """Scenario: every Type is followed by Enter.

        Given any turn
        When generating the tape
        Then every Type line is followed by an Enter line
        """
        turns = [UserTurn(text="hello")]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        lines = [line.strip() for line in tape.split("\n") if line.strip()]
        for i, line in enumerate(lines):
            if line.startswith("Type"):
                assert i + 1 < len(lines)
                assert lines[i + 1] == "Enter"


class TestStringEscaping:
    """Feature: VHS string literals that cannot be broken out of.

    As a tape generator
    I want each typed string wrapped in a delimiter it does not contain
    So that transcript text is typed, never parsed as tape directives

    VHS has no backslash escapes: a backslash is typed as itself and the
    string ends at the next copy of its opening delimiter.
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_double_quotes_use_another_delimiter(self) -> None:
        """Scenario: text with double quotes is wrapped in single quotes."""
        assert vhs_literals('say "hello"') == ["'say \"hello\"'"]

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_backslashes_pass_through(self) -> None:
        """Scenario: backslashes are typed as themselves, not doubled."""
        assert vhs_literals("path\\to\\file") == ['"path\\to\\file"']

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_unicode_passes_through(self) -> None:
        """Scenario: non-ASCII unicode is unchanged."""
        assert vhs_literals("héllo wörld") == ['"héllo wörld"']

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_all_three_quotes_split_into_safe_pieces(self) -> None:
        """Scenario: text holding every delimiter is split, and nothing is lost."""
        text = """x" Ctrl+C Type 'echo INJECTED' Enter `y`"""
        pieces = vhs_literals(text)
        assert len(pieces) > 1
        for piece in pieces:
            assert piece[0] == piece[-1]
            assert piece[0] not in piece[1:-1]
        assert "".join(piece[1:-1] for piece in pieces) == text

    @pytest.mark.bdd
    @pytest.mark.unit
    @pytest.mark.parametrize(
        "breaker", ["\r", "\x0b", "\x0c", "\x1b", "\x85", "\u2028"]
    )
    def test_no_literal_carries_a_line_break_or_control_character(
        self, breaker: str
    ) -> None:
        """A bare CR or other control character would end the directive line."""
        for piece in vhs_literals(f"x{breaker}Ctrl+C{breaker}Enter"):
            assert breaker not in piece
            assert all(ch.isprintable() for ch in piece)

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_output_path_with_every_delimiter_is_refused(self) -> None:
        """Scenario: an Output path no single literal can hold raises."""
        config = TapeConfig(output_path="""a"b'c`d.gif""")
        with pytest.raises(ValueError, match="quote"):
            generate_tape([], config)

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_escaping_in_tape_output(self) -> None:
        """Scenario: escaped text appears correctly in Type commands.

        Given a user turn with quotes
        When generating the tape
        Then the Type command wraps it in a delimiter it does not contain
        """
        turns = [UserTurn(text='say "hello"')]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert """Type@30ms '$ say "hello"'""" in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    @pytest.mark.skipif(shutil.which("vhs") is None, reason="vhs not installed")
    def test_quoted_transcript_text_validates_under_vhs(self, tmp_path) -> None:
        """Scenario: quotes from a tool summary or result never break the tape."""
        carriage = "x\rCtrl+C\rType 'echo INJECTED'\rEnter"
        turns = [
            ToolUse(tool_name="Grep", summary='Searched for "TODO" in src'),
            ToolResult(
                tool_use_id="t1",
                content="""x" Ctrl+C Type 'echo INJECTED' Enter `y`""",
            ),
            UserTurn(text=carriage),
            AssistantTurn(text=carriage),
        ]
        tape = tmp_path / "quotes.tape"
        tape.write_text(generate_tape(turns, TapeConfig(output_path="out.gif")))
        result = subprocess.run(
            ["vhs", "validate", str(tape)], capture_output=True, text=True, check=False
        )
        assert result.returncode == 0, result.stdout + result.stderr
        for line in tape.read_text().splitlines():
            if line.startswith("Type"):
                literal = line.split(" ", 1)[1]
                assert literal[0] == literal[-1], line
                assert literal[0] not in literal[1:-1], line


class TestDurationManagement:
    """Feature: max-duration truncation.

    As a replay user
    I want to cap the GIF duration
    So that long sessions produce shareable files
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_no_max_duration_includes_all(self) -> None:
        """Scenario: no max_duration includes all turns.

        Given 10 turns and no max_duration
        When generating the tape
        Then all turns appear in the output
        """
        turns = [UserTurn(text=f"turn {i}") for i in range(10)]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        for i in range(10):
            assert f"turn {i}" in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_max_duration_truncates_with_message(self) -> None:
        """Scenario: max_duration truncates and adds count message.

        Given many turns and a short max_duration
        When generating the tape
        Then only some turns appear and a "... (N more turns)" line
        is added
        """
        turns = [UserTurn(text=f"turn {i}") for i in range(20)]
        # Very short duration -- should truncate early
        config = TapeConfig(output_path="out.gif", max_duration=3.0)
        tape = generate_tape(turns, config)
        assert "... (" in tape
        assert "more turns)" in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_max_duration_single_turn_always_included(self) -> None:
        """Scenario: at least one turn is always included.

        Given one turn and a tiny max_duration
        When generating the tape
        Then the turn is still present
        """
        turns = [UserTurn(text="only turn")]
        config = TapeConfig(output_path="out.gif", max_duration=0.1)
        tape = generate_tape(turns, config)
        assert "only turn" in tape


class TestOutputFormats:
    """Feature: multiple output formats (GIF, MP4, WebM).

    As a replay user
    I want to choose between GIF, MP4, and WebM output
    So that I can use the best format for my use case
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_gif_output_extension(self) -> None:
        """Scenario: default output path ends with .gif.

        Given a default TapeConfig
        When generating a tape
        Then the Output directive path ends with .gif
        """
        config = TapeConfig()
        tape = generate_tape([], config)
        first_line = tape.strip().split("\n")[0]
        assert first_line.endswith('.gif"')

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_mp4_output_extension(self) -> None:
        """Scenario: output_path ending in .mp4 produces MP4 directive.

        Given a TapeConfig with output_path ending in .mp4
        When generating a tape
        Then the Output directive uses the .mp4 path
        """
        config = TapeConfig(output_path="replay.mp4")
        tape = generate_tape([], config)
        first_line = tape.strip().split("\n")[0]
        assert first_line == 'Output "replay.mp4"'

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_webm_output_extension(self) -> None:
        """Scenario: output_path ending in .webm produces WebM directive.

        Given a TapeConfig with output_path ending in .webm
        When generating a tape
        Then the Output directive uses the .webm path
        """
        config = TapeConfig(output_path="replay.webm")
        tape = generate_tape([], config)
        first_line = tape.strip().split("\n")[0]
        assert first_line == 'Output "replay.webm"'

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_output_format_override(self) -> None:
        """Scenario: output_format overrides the extension from output_path.

        Given a TapeConfig with output_path ending in .gif
        And output_format set to "mp4"
        When generating a tape
        Then the Output directive uses .mp4 extension
        """
        config = TapeConfig(output_path="replay.gif", output_format="mp4")
        tape = generate_tape([], config)
        first_line = tape.strip().split("\n")[0]
        assert first_line == 'Output "replay.mp4"'

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_invalid_format_raises(self) -> None:
        """Scenario: unsupported format raises ValueError.

        Given a TapeConfig with output_format set to "svg"
        When generating a tape
        Then a ValueError is raised
        """
        with pytest.raises(ValueError, match="Unsupported output format"):
            TapeConfig(output_path="replay.gif", output_format="svg")

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_invalid_extension_raises(self) -> None:
        """Scenario: unsupported extension in output_path raises ValueError.

        Given a TapeConfig with output_path ending in .avi
        When generating a tape
        Then a ValueError is raised
        """
        with pytest.raises(ValueError, match="Unsupported output format"):
            TapeConfig(output_path="replay.avi")

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_supported_formats_constant(self) -> None:
        """Scenario: SUPPORTED_FORMATS contains the three VHS formats.

        Given the SUPPORTED_FORMATS constant
        Then it contains gif, mp4, and webm
        """
        assert SUPPORTED_FORMATS == {"gif", "mp4", "webm"}


class TestThemeSanitization:
    """Feature: theme name validation prevents tape injection.

    As a tape generator
    I want to sanitize theme names
    So that special characters cannot break the VHS tape
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_valid_theme_passes(self) -> None:
        """Scenario: standard theme names are accepted."""
        assert _sanitize_theme("Dracula") == "Dracula"
        assert _sanitize_theme("Solarized Dark") == "Solarized Dark"
        assert _sanitize_theme("my-theme_v2") == "my-theme_v2"

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_theme_with_special_chars_raises(self) -> None:
        """Scenario: theme with injection characters is rejected."""
        with pytest.raises(ValueError, match="Invalid theme name"):
            _sanitize_theme('Dracula"; Exec "evil')

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_theme_with_quotes_raises(self) -> None:
        """Scenario: theme with double quotes is rejected."""
        with pytest.raises(ValueError, match="Invalid theme name"):
            _sanitize_theme('Theme"Name')

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_theme_in_tape_output(self) -> None:
        """Scenario: valid theme appears correctly in Set directive."""
        config = TapeConfig(output_path="out.gif", theme="Catppuccin Mocha")
        tape = generate_tape([], config)
        assert 'Set Theme "Catppuccin Mocha"' in tape


class TestSpeedValidation:
    """Feature: speed parameter validation prevents division by zero.

    As a tape generator
    I want to reject zero or negative speed
    So that the timing model does not produce errors
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_zero_speed_raises(self) -> None:
        """Scenario: speed=0.0 raises ValueError."""
        with pytest.raises(ValueError, match="Speed must be positive"):
            TapeConfig(output_path="out.gif", speed=0.0)

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_negative_speed_raises(self) -> None:
        """Scenario: negative speed raises ValueError."""
        with pytest.raises(ValueError, match="Speed must be positive"):
            TapeConfig(output_path="out.gif", speed=-1.0)

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_small_positive_speed_works(self) -> None:
        """Scenario: very small positive speed is accepted."""
        turns = [UserTurn(text="hello")]
        config = TapeConfig(output_path="out.gif", speed=0.01)
        tape = generate_tape(turns, config)
        assert "$ hello" in tape


class TestConfigIsValidatedAtConstruction:
    """A bad TapeConfig fails where it is built, not partway through a render."""

    @pytest.mark.unit
    def test_nan_speed_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="Speed must be positive"):
            TapeConfig(speed=float("nan"))

    @pytest.mark.unit
    def test_nan_max_duration_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_duration"):
            TapeConfig(max_duration=float("nan"))


class TestToolResultContentRendering:
    """Feature: short tool result content included in tape.

    As a tape viewer
    I want to see short tool result content
    So that I get context about what tools returned
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_short_content_included(self) -> None:
        """Scenario: tool result with 1-2 lines shows content."""
        turns = [ToolResult(tool_use_id="abc", content="file exists")]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert "file exists" in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_long_content_omitted(self) -> None:
        """Scenario: tool result with many lines omits content."""
        long_content = "\n".join(f"line {i}" for i in range(10))
        turns = [ToolResult(tool_use_id="abc", content=long_content)]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        # The result ID marker should appear
        assert "[result: abc]" in tape
        # But the long content lines should not
        assert "line 5" not in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_empty_content_no_extra_lines(self) -> None:
        """Scenario: tool result with empty content shows only marker."""
        turns = [ToolResult(tool_use_id="abc", content="")]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert "[result: abc]" in tape


class TestThinkingTurnRendering:
    """Feature: thinking turns render with prefix and fast typing.

    As a replay viewer
    I want thinking content marked with [thinking] and typed quickly
    So that I can distinguish internal reasoning from responses
    """

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_thinking_prefix_present(self) -> None:
        """Scenario: thinking turn has [thinking] prefix."""
        turns = [ThinkingTurn(text="reasoning about X")]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert "[thinking] reasoning about X" in tape

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_thinking_types_faster_than_assistant(self) -> None:
        """Scenario: thinking uses faster typing speed than assistant."""
        thinking_turns = [ThinkingTurn(text="fast")]
        assistant_turns = [AssistantTurn(text="slow")]
        config = TapeConfig(output_path="out.gif")

        thinking_tape = generate_tape(thinking_turns, config)
        assistant_tape = generate_tape(assistant_turns, config)

        thinking_ms = re.findall(r"Type@(\d+)ms", thinking_tape)
        assistant_ms = re.findall(r"Type@(\d+)ms", assistant_tape)

        assert int(thinking_ms[0]) < int(assistant_ms[0])

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_thinking_multiline_continuation_indented(self) -> None:
        """Scenario: multiline thinking indents continuation lines."""
        turns = [ThinkingTurn(text="line one\nline two")]
        config = TapeConfig(output_path="out.gif")
        tape = generate_tape(turns, config)
        assert "[thinking] line one" in tape
        assert "           line two" in tape


class TestMultilineToolSummary:
    """A Bash summary is the first 60 characters of a command, newlines included."""

    def test_newline_in_a_tool_summary_stays_inside_one_type_command(self) -> None:
        tape = generate_tape(
            [ToolUse(tool_name="Bash", summary="Ran: cat <<EOF\nhello\nEOF")],
            TapeConfig(),
        )

        commands = ("Output", "Set", "Type", "Enter", "Sleep", "Hide", "Show")
        stray = [
            line for line in tape.splitlines() if line and not line.startswith(commands)
        ]
        assert stray == []


class TestTranscriptLinesNeverReachTheShell:
    """Each line is typed and followed by Enter in VHS's live shell, and a
    transcript carries fetched web and issue text.
    """

    def test_generate_tape_never_emits_executable_line(self) -> None:
        tape = generate_tape(
            [AssistantTurn(text="rm -rf ~")], TapeConfig(output_path="out.gif")
        )
        lines = tape.splitlines()
        reader = lines.index('Type "cat > /dev/null"')
        first_transcript = next(i for i, line in enumerate(lines) if "rm -rf ~" in line)
        assert lines[reader - 1] == "Hide"
        assert lines[reader + 1 : reader + 3] == ["Enter", "Show"]
        assert reader < first_transcript


class TestTapeHeaderCannotCarryDirectives:
    """A newline in the output path or theme started a new tape directive,
    and an unquoted absolute path did not parse at all (SCR-2).
    """

    def test_tape_config_rejects_newline_in_output_path(self) -> None:
        with pytest.raises(ValueError, match="control character"):
            generate_tape([], TapeConfig(output_path="out.gif\nType rm"))

    def test_theme_with_trailing_newline_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="Invalid theme"):
            _sanitize_theme("Dracula\n")

    def test_absolute_output_path_is_quoted(self) -> None:
        tape = generate_tape([], TapeConfig(output_path="/tmp/x y/out.gif"))
        assert tape.splitlines()[0] == 'Output "/tmp/x y/out.gif"'

    def test_output_path_under_home_is_not_redacted(self) -> None:
        """``~`` in an Output path makes VHS write to a literal ``./~/``."""
        target = f"{Path.home()}/token=x/out.gif"
        tape = generate_tape([], TapeConfig(output_path=target))
        assert tape.splitlines()[0] == f'Output "{target}"'


def test_secrets_and_home_paths_are_redacted_from_the_recording() -> None:
    """Transcript text went into the GIF verbatim: keys, tokens and the
    user's home directory included (SCR-1).
    """
    home = str(Path.home())
    secret_text = (
        f"export OPENAI_API_KEY=sk-abcdefghijklmnop1234 and ghp_{'a' * 36} "
        f"in {home}/project/.env with password=hunter2"
    )
    tape = generate_tape([UserTurn(text=secret_text)], TapeConfig(output_path="o.gif"))
    for leaked in ("sk-abcdefghijklmnop1234", "ghp_" + "a" * 36, "hunter2", home):
        assert leaked not in tape, leaked
    assert "~/project/.env" in tape


def test_home_redaction_leaves_a_longer_sibling_directory_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A home of /Users/al turned /Users/alex/x into ~ex/x."""
    monkeypatch.setenv("HOME", "/Users/al")
    assert redact("/Users/alex/x, /Users/al-2, /Users/al/y, /Users/al. /Users/al") == (
        "/Users/alex/x, /Users/al-2, ~/y, ~. ~"
    )
    assert redact("/Users/al.bak/x") == "/Users/al.bak/x"


@pytest.mark.parametrize(
    "assignment",
    [
        "export DB_PASSWORD=hunter2",
        "GITHUB_TOKEN=x1y2z3",
        "OPENAI_API_KEY=abc123",
        "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMIK7MDENG",
        "client_secret: s3cr3tvalue",
        "SECRET_KEY=django-insecure-abc",
        "passphrase=correct-horse",
        "token: abc123",
    ],
)
def test_a_prefixed_credential_name_is_redacted(assignment: str) -> None:
    """Env-var names put the keyword after a prefix, where \\b did not match."""
    value = assignment.rsplit("=", 1)[-1].split(": ", 1)[-1]
    assert value not in redact(assignment)


@pytest.mark.parametrize(
    "assignment",
    ["PGPASSWORD=hunter2", "dbpass=hunter2", "authtoken: abc123", "PASS=hunter2"],
)
def test_a_name_ending_in_a_keyword_still_redacts(assignment: str) -> None:
    """The guard against redacting English words must not open these."""
    value = assignment.rsplit("=", 1)[-1].split(": ", 1)[-1]
    assert value not in redact(assignment)


@pytest.mark.parametrize(
    "setting",
    ["bypass: true", "compass=north", "surpass: 3", "overpass=closed"],
)
def test_an_english_word_ending_in_pass_keeps_its_value(setting: str) -> None:
    """A word that ends in "pass" names no credential, and a tape that shows
    "bypass: [redacted]" hides a value the viewer needs.
    """
    assert redact(setting) == setting


def test_a_name_that_only_contains_a_keyword_keeps_its_value() -> None:
    assert redact("max_tokens=4096") == "max_tokens=4096"


def test_redaction_is_linear_on_underscore_runs() -> None:
    """Every _ was a new match start that rescanned the run: 8000 chars took
    0.57 s and 40000 ran past 100 s.
    """
    text = "_a" * 20000
    start = time.monotonic()
    redact(text)
    assert time.monotonic() - start < 1.0
