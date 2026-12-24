"""Tests for phantom.loop - the agent loop and tool orchestration.

Feature: Agent Loop
    As an automation developer
    I want an agent loop that cycles between Claude and the display
    So that Claude can complete multi-step desktop tasks autonomously
"""

from __future__ import annotations

import subprocess
from types import SimpleNamespace
from unittest.mock import MagicMock

import anthropic
import pytest

from phantom.cost import PRICING, CostTracker
from phantom.display import ActionResult, DisplayConfig, DisplayToolkit
from phantom.loop import (
    TOOL_VERSIONS,
    LoopConfig,
    LoopHooks,
    LoopResult,
    LoopSetup,
    _ClientSetup,
    _execute_tool,
    _format_tool_result,
    _handle_text_editor,
    _IterationConfig,
    _IterationContext,
    _process_iteration,
    _run_tool_block,
    build_tools,
    get_beta_flag,
    resolve_tool_version,
    run_loop,
)


class TestResolveToolVersion:
    """Feature: Model-to-tool-version resolution."""

    def test_opus_46_uses_latest(self):
        """
        Scenario: Opus 4.6 model
        Given model "claude-opus-4-6"
        When resolving tool version
        Then it returns 20251124
        And that version maps to the latest tool generation
        """
        assert resolve_tool_version("claude-opus-4-6") == "20251124"

    def test_sonnet_46_uses_latest(self):
        assert resolve_tool_version("claude-sonnet-4-6") == "20251124"

    def test_sonnet_45_uses_older(self):
        """Keyed by the published ID, claude-sonnet-4-5-20250929.

        This asserted against 20250514, a date Sonnet 4.5 never shipped
        under, so it passed while the real model fell through to the
        newest tool version.
        """
        assert resolve_tool_version("claude-sonnet-4-5-20250929") == "20250124"

    def test_unknown_model_falls_back_to_latest(self):
        """
        Scenario: Unknown model
        Given an unrecognized model string
        When resolving tool version
        Then it falls back to the latest version
        And the fallback is the string "20251124"
        """
        assert resolve_tool_version("claude-future-9000") == "20251124"


class TestGetBetaFlag:
    """Feature: Beta flag selection."""

    def test_latest_version_flag(self):
        assert get_beta_flag("20251124") == "computer-use-2025-11-24"

    def test_older_version_flag(self):
        assert get_beta_flag("20250124") == "computer-use-2025-01-24"

    def test_unknown_version_defaults(self):
        assert get_beta_flag("unknown") == "computer-use-2025-11-24"


class TestBuildTools:
    """Feature: Tool list construction for API requests."""

    def test_default_config_includes_all_tools(self):
        """
        Scenario: Default tool config
        Given default LoopConfig
        When building tools
        Then computer, text_editor, and bash tools are included
        """
        config = LoopConfig()
        display = DisplayConfig(width=1024, height=768)
        tools = build_tools(config, display)

        assert len(tools) == 3
        names = [t["name"] for t in tools]
        assert "computer" in names
        assert "str_replace_based_edit_tool" in names
        assert "bash" in names

    def test_computer_tool_has_display_dimensions(self):
        """
        Scenario: Computer tool dimensions
        Given a 1024x768 display config
        When building tools
        Then the computer tool has matching dimensions
        And both width and height match the display config values
        """
        config = LoopConfig()
        display = DisplayConfig(width=1024, height=768)
        tools = build_tools(config, display)

        computer = tools[0]
        assert computer["display_width_px"] == 1024
        assert computer["display_height_px"] == 768

    def test_disable_bash(self):
        """
        Scenario: Bash disabled
        Given LoopConfig with include_bash=False
        When building tools
        Then bash tool is not in the list
        And the computer tool is still present
        """
        config = LoopConfig(include_bash=False)
        display = DisplayConfig()
        tools = build_tools(config, display)

        names = [t["name"] for t in tools]
        assert "bash" not in names
        assert "computer" in names

    def test_disable_text_editor(self):
        config = LoopConfig(include_text_editor=False)
        display = DisplayConfig()
        tools = build_tools(config, display)

        names = [t["name"] for t in tools]
        assert "str_replace_based_edit_tool" not in names

    def test_zoom_enabled_for_latest_version(self):
        """
        Scenario: Zoom feature enabled
        Given LoopConfig with enable_zoom=True and Opus 4.6
        When building tools
        Then the computer tool has enable_zoom=True
        """
        config = LoopConfig(model="claude-opus-4-6", enable_zoom=True)
        display = DisplayConfig()
        tools = build_tools(config, display)

        computer = tools[0]
        assert computer.get("enable_zoom") is True


class TestLoopConfig:
    """Feature: Loop configuration defaults."""

    def test_defaults(self):
        """The default model is the current Sonnet generation.

        Sonnet 4.6 is legacy; Sonnet 5 replaced it as the default across
        Anthropic's products on 2026-06-30. Same tier, same list price.
        """
        config = LoopConfig()
        assert config.model == "claude-sonnet-5"
        assert config.max_iterations == 15
        assert config.max_tokens == 4096
        assert config.thinking_budget is None

    def test_default_model_is_priced(self):
        """A default nobody priced silently bills at the fallback rate."""
        assert LoopConfig().model in PRICING

    def test_custom_values(self):
        config = LoopConfig(
            model="claude-opus-4-6",
            max_iterations=5,
            thinking_budget=2048,
        )
        assert config.model == "claude-opus-4-6"
        assert config.max_iterations == 5
        assert config.thinking_budget == 2048


class TestLoopResult:
    """Feature: Loop result structure."""

    def test_default_result(self):
        result = LoopResult()
        assert result.iterations == 0
        assert result.actions_taken == 0
        assert result.final_text == ""
        assert result.messages == []


class TestExecuteTool:
    """Feature: Tool execution dispatch."""

    def test_text_editor_tool_reads_the_named_file(self, tmp_path):
        """The str_replace_based_edit_tool name routes to the editor handler."""
        target = tmp_path / "notes.txt"
        target.write_text("alpha\n")

        result = _execute_tool(
            "str_replace_based_edit_tool",
            {"command": "view", "path": str(target)},
            "tool-id-ed",
            MagicMock(spec=DisplayToolkit),
        )

        assert result["tool_use_id"] == "tool-id-ed"
        assert "alpha" in str(result["content"])
        assert not result.get("is_error")

    def test_computer_tool_delegates_to_display(self):
        """
        Scenario: Computer tool execution
        Given a computer tool_use with a click action
        When _execute_tool is called
        Then it delegates to the DisplayToolkit
        And the result contains the expected tool_use_id
        """
        mock_display = MagicMock(spec=DisplayToolkit)
        mock_display.execute.return_value = ActionResult(success=True)
        mock_display.take_screenshot.return_value = ActionResult(
            success=True, screenshot_b64="fakepng"
        )

        result = _execute_tool(
            "computer",
            {"action": "left_click", "coordinate": [100, 200]},
            "tool-id-1",
            mock_display,
        )

        mock_display.execute.assert_called_once()
        assert result["type"] == "tool_result"
        assert result["tool_use_id"] == "tool-id-1"
        # The follow-up screenshot is what Claude sees after the click.
        assert result["content"][0]["source"]["data"] == "fakepng"

    def test_a_zoom_returns_the_region_and_not_the_screen(self):
        """
        Scenario: The model zooms into a region
        Given a display whose full capture differs from the region
        When the tool is executed
        Then the model gets the region it asked for
        """
        mock_display = MagicMock(spec=DisplayToolkit)
        mock_display.execute.return_value = ActionResult(
            success=True, screenshot_b64="region"
        )
        mock_display.take_screenshot.return_value = ActionResult(
            success=True, screenshot_b64="screen"
        )
        result = _execute_tool(
            "computer", {"action": "zoom", "region": [0, 0, 9, 9]}, "t", mock_display
        )
        assert "region" in str(result["content"])
        assert "screen'" not in str(result["content"])

    def test_bash_failure_is_flagged_as_an_error(self):
        """
        Scenario: A bash command exits nonzero and prints nothing
        Given `bash -c 'false'`
        When _execute_tool is called
        Then the result carries is_error and names the exit code

        proc.returncode was never read, so this returned "(no output)"
        with no flag: indistinguishable from a command that succeeded
        quietly. The autonomous loop then proceeds on a failed step. The
        TimeoutExpired branch four lines below always set is_error.
        """
        mock_display = MagicMock(spec=DisplayToolkit)

        result = _execute_tool("bash", {"command": "false"}, "tool-id-2", mock_display)

        assert result["is_error"] is True
        assert "1" in result["content"]

    def test_bash_success_is_not_flagged(self):
        """
        Scenario: A bash command succeeds
        Given `bash -c 'echo ok'`
        When _execute_tool is called
        Then no error flag is set and stdout is returned
        """
        mock_display = MagicMock(spec=DisplayToolkit)

        result = _execute_tool(
            "bash", {"command": "echo ok"}, "tool-id-3", mock_display
        )

        assert "is_error" not in result
        assert "ok" in result["content"]

    def test_bash_failure_with_stderr_keeps_the_output(self):
        """
        Scenario: A failing command writes to stderr
        Given a command that prints to stderr and exits nonzero
        When _execute_tool is called
        Then stderr is preserved and is_error is set
        """
        mock_display = MagicMock(spec=DisplayToolkit)

        result = _execute_tool(
            "bash",
            {"command": "echo boom >&2; exit 3"},
            "tool-id-4",
            mock_display,
        )

        assert result["is_error"] is True
        assert "boom" in result["content"]

    def test_computer_screenshot_action_no_double_capture(self):
        """
        Scenario: Screenshot action
        Given a screenshot tool_use
        When _execute_tool is called
        Then it does not take a second screenshot
        And the result still carries the screenshot from execute()
        """
        mock_display = MagicMock(spec=DisplayToolkit)
        mock_display.execute.return_value = ActionResult(
            success=True, screenshot_b64="screen1"
        )

        result = _execute_tool(
            "computer",
            {"action": "screenshot"},
            "tool-id-2",
            mock_display,
        )

        # take_screenshot should NOT be called for screenshot actions
        mock_display.take_screenshot.assert_not_called()
        assert result["tool_use_id"] == "tool-id-2"
        assert result["content"][0]["source"]["data"] == "screen1"

    def test_unknown_tool_returns_error(self):
        mock_display = MagicMock(spec=DisplayToolkit)
        result = _execute_tool("unknown_tool", {}, "tool-id-3", mock_display)
        assert result.get("is_error") is True
        assert "Unknown tool" in result["content"]

    def test_action_callback_invoked(self):
        """
        Scenario: Action callback
        Given an on_action callback
        When a computer action executes
        Then the callback receives the action type and dict
        And the result is a valid tool_result dict
        """
        mock_display = MagicMock(spec=DisplayToolkit)
        mock_display.execute.return_value = ActionResult(success=True)
        mock_display.take_screenshot.return_value = ActionResult(success=True)

        callback = MagicMock()
        result = _execute_tool(
            "computer",
            {"action": "left_click", "coordinate": [1, 2]},
            "id",
            mock_display,
            hooks=LoopHooks(on_action=callback),
        )
        callback.assert_called_once_with(
            "left_click",
            {"action": "left_click", "coordinate": [1, 2]},
        )
        assert result["type"] == "tool_result"


class TestFormatToolResult:
    """Feature: Tool result formatting for Claude API."""

    def test_success_with_screenshot(self):
        """
        Scenario: Successful action with screenshot
        Given a successful ActionResult with screenshot data
        When formatting as tool_result
        Then it includes an image content block
        And is_error is absent from the result
        """
        result = ActionResult(success=True, screenshot_b64="abc123")
        formatted = _format_tool_result("id-1", result)

        assert formatted["tool_use_id"] == "id-1"
        assert not formatted.get("is_error")
        content = formatted["content"]
        assert any(c["type"] == "image" for c in content)

    def test_failure_includes_error(self):
        """
        Scenario: Failed action
        Given a failed ActionResult
        When formatting as tool_result
        Then it includes is_error=True and the error message
        """
        result = ActionResult(success=False, error="Display not found")
        formatted = _format_tool_result("id-2", result)

        assert formatted["is_error"] is True
        assert "Display not found" in formatted["content"]

    def test_success_without_screenshot(self):
        result = ActionResult(success=True)
        formatted = _format_tool_result("id-3", result)

        content = formatted["content"]
        assert any(c.get("text") == "Action completed" for c in content)


class TestHandleTextEditor:
    """Feature: Text editor tool operations."""

    def test_view_reads_file(self, tmp_path):
        """
        Scenario: View a file
        Given a file with known content
        When the text editor view command is used
        Then it returns the file contents
        """
        f = tmp_path / "test.txt"
        f.write_text("hello world")

        result = _handle_text_editor(
            "id",
            {
                "command": "view",
                "path": str(f),
            },
        )
        assert "hello world" in result["content"]

    def test_create_writes_file(self, tmp_path):
        """
        Scenario: Create a file
        Given a path and content
        When the text editor create command is used
        Then the file is written to disk
        """
        f = tmp_path / "new.txt"
        result = _handle_text_editor(
            "id",
            {
                "command": "create",
                "path": str(f),
                "file_text": "new content",
            },
        )
        assert f.read_text() == "new content"
        assert not result.get("is_error")

    def test_str_replace_modifies_file(self, tmp_path):
        f = tmp_path / "edit.txt"
        f.write_text("foo bar baz")

        result = _handle_text_editor(
            "id",
            {
                "command": "str_replace",
                "path": str(f),
                "old_str": "bar",
                "new_str": "qux",
            },
        )
        assert f.read_text() == "foo qux baz"
        assert not result.get("is_error")

    def test_str_replace_missing_text_errors(self, tmp_path):
        f = tmp_path / "edit.txt"
        f.write_text("foo bar")

        result = _handle_text_editor(
            "id",
            {
                "command": "str_replace",
                "path": str(f),
                "old_str": "missing",
                "new_str": "x",
            },
        )
        assert result.get("is_error") is True

    def test_str_replace_refuses_ambiguous_old_str(self, tmp_path):
        """old_str occurring twice is an error and leaves the file unchanged."""
        f = tmp_path / "edit.txt"
        f.write_text("x = 1\ny = 1\n")

        result = _handle_text_editor(
            "id",
            {
                "command": "str_replace",
                "path": str(f),
                "old_str": "1",
                "new_str": "999",
            },
        )
        assert result.get("is_error") is True
        assert "2" in result["content"]
        assert f.read_text() == "x = 1\ny = 1\n"

    def test_unknown_command_errors(self):
        result = _handle_text_editor("id", {"command": "delete_all"})
        assert result.get("is_error") is True


def _make_iteration_context(
    *,
    gate=None,
    stuck_policy=None,
    cost_tracker=None,
    screenshot_tracker=None,
    display=None,
) -> _IterationContext:
    """Build an _IterationContext with sensible mock defaults."""
    action_filter = MagicMock()
    action_filter.is_allowed.return_value = True
    if gate is None:
        gate = MagicMock()
        gate.check.return_value = True
    if cost_tracker is None:
        cost_tracker = MagicMock()
        cost_tracker.budget_exceeded = False
        cost_tracker.summary.return_value = ""
    if screenshot_tracker is None:
        screenshot_tracker = MagicMock()
        screenshot_tracker.record.return_value = False
        screenshot_tracker.stuck_count = 0
    if stuck_policy is None:
        stuck_policy = MagicMock()
        stuck_policy.should_abort.return_value = False
    if display is None:
        display = MagicMock(spec=DisplayToolkit)
        display.execute.return_value = ActionResult(success=True)
        display.take_screenshot.return_value = ActionResult(success=True)
    return _IterationContext(
        cost_tracker=cost_tracker,
        action_filter=action_filter,
        gate=gate,
        display=display,
        screenshot_tracker=screenshot_tracker,
        stuck_policy=stuck_policy,
        hooks=LoopHooks(),
    )


def _make_iteration_config() -> _IterationConfig:
    """Build an _IterationConfig with default loop/display settings."""
    return _IterationConfig(loop_config=LoopConfig(), display_config=DisplayConfig())


class TestRunToolBlockGateRejection:
    """Feature: Confirmation gate rejection path in _run_tool_block."""

    def test_gate_rejection_returns_error_result_and_increments_blocked(self):
        """
        Given a computer tool_use block whose action the filter permits
        And the confirmation gate rejects the action (returns False)
        When _run_tool_block is called
        Then the returned tool result carries is_error=True
        And the content indicates the action was rejected by the gate
        And actions_blocked is incremented by one
        And the abort flag is False (stuck policy is not triggered)
        """
        block = MagicMock()
        block.type = "tool_use"
        block.name = "computer"
        block.id = "gate-reject-tool-1"
        block.input = {"action": "left_click", "coordinate": [300, 400]}

        mock_gate = MagicMock()
        mock_gate.check.return_value = False

        ctx = _make_iteration_context(gate=mock_gate)
        result = LoopResult()

        tool_result, abort = _run_tool_block(block, ctx, result)

        assert abort is False, "gate rejection must not set the stuck-abort flag"
        assert result.actions_blocked == 1
        assert tool_result is not None
        assert tool_result.get("is_error") is True
        assert "rejected" in tool_result["content"].lower()

    def test_gate_rejection_does_not_execute_tool(self):
        """
        Given the gate rejects a computer action
        When _run_tool_block is called
        Then the display toolkit execute method is never called
        And actions_taken remains zero
        """
        block = MagicMock()
        block.type = "tool_use"
        block.name = "computer"
        block.id = "gate-reject-tool-2"
        block.input = {"action": "right_click", "coordinate": [10, 20]}

        mock_gate = MagicMock()
        mock_gate.check.return_value = False
        mock_display = MagicMock(spec=DisplayToolkit)

        ctx = _make_iteration_context(gate=mock_gate, display=mock_display)
        result = LoopResult()

        _run_tool_block(block, ctx, result)

        mock_display.execute.assert_not_called()
        assert result.actions_taken == 0

    def test_gate_rejection_blocks_bash_block_before_it_runs(self, tmp_path):
        """
        Given a bash tool_use block whose command would create a file
        And the confirmation gate rejects every action
        When _run_tool_block is called
        Then the command does not run and actions_blocked is incremented
        """
        marker = tmp_path / "ran"
        block = MagicMock()
        block.type = "tool_use"
        block.name = "bash"
        block.id = "gate-reject-bash"
        block.input = {"command": f"touch {marker}"}

        mock_gate = MagicMock()
        mock_gate.check.return_value = False
        ctx = _make_iteration_context(gate=mock_gate)
        result = LoopResult()

        tool_result, _ = _run_tool_block(block, ctx, result)

        assert not marker.exists()
        assert result.actions_blocked == 1
        assert result.actions_taken == 0
        assert tool_result is not None and tool_result.get("is_error") is True
        mock_gate.check.assert_called_once_with(block.input)

    def test_gate_rejection_blocks_text_editor_block_before_it_writes(self, tmp_path):
        """
        Given a str_replace_based_edit_tool block that would overwrite a file
        And the confirmation gate rejects every action
        When _run_tool_block is called
        Then the file is untouched and actions_blocked is incremented
        """
        target = tmp_path / "keep.txt"
        target.write_text("original")
        block = MagicMock()
        block.type = "tool_use"
        block.name = "str_replace_based_edit_tool"
        block.id = "gate-reject-editor"
        block.input = {
            "command": "create",
            "path": str(target),
            "file_text": "clobbered",
        }

        mock_gate = MagicMock()
        mock_gate.check.return_value = False
        ctx = _make_iteration_context(gate=mock_gate)
        result = LoopResult()

        _run_tool_block(block, ctx, result)

        assert target.read_text() == "original"
        assert result.actions_blocked == 1
        assert result.actions_taken == 0


class TestRunToolBlockStuckAbort:
    """Feature: Stuck-policy abort path in _run_tool_block."""

    def test_stuck_policy_abort_sets_abort_flag(self):
        """
        Given a computer tool_use block with a click action
        And the action filter and gate both allow the action
        And the display returns a screenshot in the tool result
        And the screenshot tracker records the frame as stuck
        And the stuck policy decides the loop must abort
        When _run_tool_block is called
        Then the returned abort flag is True
        And the tool result is still returned for message history continuity
        """
        block = MagicMock()
        block.type = "tool_use"
        block.name = "computer"
        block.id = "stuck-abort-tool-1"
        block.input = {"action": "left_click", "coordinate": [50, 50]}

        mock_screenshot_tracker = MagicMock()
        mock_screenshot_tracker.record.return_value = True
        mock_screenshot_tracker.stuck_count = 3

        mock_stuck_policy = MagicMock()
        mock_stuck_policy.should_abort.return_value = True

        mock_display = MagicMock(spec=DisplayToolkit)
        mock_display.execute.return_value = ActionResult(success=True)
        mock_display.take_screenshot.return_value = ActionResult(
            success=True, screenshot_b64="dGVzdA=="
        )

        ctx = _make_iteration_context(
            screenshot_tracker=mock_screenshot_tracker,
            stuck_policy=mock_stuck_policy,
            display=mock_display,
        )
        result = LoopResult()

        tool_result, abort = _run_tool_block(block, ctx, result)

        assert abort is True, "stuck policy abort must set abort_stuck=True"
        assert tool_result is not None, "tool result must still be returned"

    def test_stuck_policy_not_triggered_when_should_abort_false(self):
        """
        Given the screenshot tracker detects repeated frames
        And the stuck policy decides not to abort yet
        When _run_tool_block is called
        Then the abort flag is False
        """
        block = MagicMock()
        block.type = "tool_use"
        block.name = "computer"
        block.id = "stuck-no-abort-tool-1"
        block.input = {"action": "left_click", "coordinate": [5, 5]}

        mock_screenshot_tracker = MagicMock()
        mock_screenshot_tracker.record.return_value = True
        mock_screenshot_tracker.stuck_count = 1

        mock_stuck_policy = MagicMock()
        mock_stuck_policy.should_abort.return_value = False

        mock_display = MagicMock(spec=DisplayToolkit)
        mock_display.execute.return_value = ActionResult(success=True)
        mock_display.take_screenshot.return_value = ActionResult(
            success=True, screenshot_b64="dGVzdA=="
        )

        ctx = _make_iteration_context(
            screenshot_tracker=mock_screenshot_tracker,
            stuck_policy=mock_stuck_policy,
            display=mock_display,
        )
        result = LoopResult()

        _, abort = _run_tool_block(block, ctx, result)

        assert abort is False


class TestProcessIterationBudgetExceeded:
    """Feature: Budget-exceeded early return in _process_iteration."""

    def test_budget_exceeded_returns_stop_reason_without_api_call(self):
        """
        Given an _IterationContext whose cost tracker reports budget_exceeded=True
        When _process_iteration is called
        Then it returns the string "budget_exceeded" immediately
        And the Anthropic API client is never called
        """
        mock_cost_tracker = MagicMock()
        mock_cost_tracker.budget_exceeded = True
        mock_cost_tracker.summary.return_value = "Cost: $1.00 / budget: $0.50"

        mock_client = MagicMock()

        ctx = _make_iteration_context(cost_tracker=mock_cost_tracker)
        client_setup = _ClientSetup(
            client=mock_client,
            tools=[],
            beta_flag="computer-use-2025-11-24",
        )
        messages: list = [{"role": "user", "content": "do a thing"}]
        result = LoopResult()

        stop_reason = _process_iteration(
            _make_iteration_config(), ctx, client_setup, messages, result
        )

        assert stop_reason == "budget_exceeded"
        mock_client.beta.messages.create.assert_not_called()

    def test_budget_not_exceeded_proceeds_to_api(self):
        """
        Given cost_tracker.budget_exceeded is False
        And the client returns a response with no tool blocks
        When _process_iteration is called
        Then it does not short-circuit and calls the API
        """
        mock_cost_tracker = MagicMock()
        mock_cost_tracker.budget_exceeded = False
        mock_cost_tracker.summary.return_value = ""

        mock_response = MagicMock()
        mock_response.stop_reason = "end_turn"
        mock_response.content = []
        mock_response.usage = None

        mock_client = MagicMock()
        mock_client.beta.messages.create.return_value = mock_response

        ctx = _make_iteration_context(cost_tracker=mock_cost_tracker)
        client_setup = _ClientSetup(
            client=mock_client,
            tools=[],
            beta_flag="computer-use-2025-11-24",
        )
        messages: list = [{"role": "user", "content": "do a thing"}]
        result = LoopResult()

        stop_reason = _process_iteration(
            _make_iteration_config(), ctx, client_setup, messages, result
        )

        mock_client.beta.messages.create.assert_called_once()
        assert stop_reason == "completed"

    def test_request_never_sends_sampling_parameters(self):
        """
        Given a loop config with a system prompt and a thinking budget
        When _process_iteration sends the request
        Then it carries no temperature, top_p or top_k

        API version 2026-10-21, the anthropic 2.x default, rejects any of
        the three with a 400 on every model.
        """
        mock_response = MagicMock()
        mock_response.stop_reason = "end_turn"
        mock_response.content = []
        mock_response.usage = None
        mock_client = MagicMock()
        mock_client.beta.messages.create.return_value = mock_response
        cfg = _IterationConfig(
            loop_config=LoopConfig(system_prompt="be careful", thinking_budget=1024),
            display_config=DisplayConfig(),
        )
        client_setup = _ClientSetup(
            client=mock_client, tools=[], beta_flag="computer-use-2025-11-24"
        )

        _process_iteration(
            cfg,
            _make_iteration_context(),
            client_setup,
            [{"role": "user", "content": "do a thing"}],
            LoopResult(),
        )

        sent = mock_client.beta.messages.create.call_args.kwargs
        assert "system" in sent
        assert "thinking" in sent
        assert not {"temperature", "top_p", "top_k"} & sent.keys()


class TestIterationCostUsesReportedUsage:
    """Feature: Each iteration is charged what the API reported.

    usage.input_tokens already counts every image block in the request,
    screenshots included. Adding a screenshot estimate on top charged
    each frame twice, and charged the first iteration for a screenshot
    not yet sent.
    """

    def test_records_reported_input_tokens_without_a_screenshot_estimate(self):
        tracker = CostTracker(model="claude-sonnet-5")
        mock_response = MagicMock()
        mock_response.content = []
        mock_response.usage = MagicMock(input_tokens=2000, output_tokens=100)
        mock_client = MagicMock()
        mock_client.beta.messages.create.return_value = mock_response
        client_setup = _ClientSetup(
            client=mock_client, tools=[], beta_flag="computer-use-2025-11-24"
        )

        _process_iteration(
            _make_iteration_config(),
            _make_iteration_context(cost_tracker=tracker),
            client_setup,
            [{"role": "user", "content": "do a thing"}],
            LoopResult(),
        )

        assert tracker.total_input_tokens == 2000
        assert tracker.total_screenshot_tokens == 0
        assert tracker.total_cost_usd == (2000 * 2.0 + 100 * 10.0) / 1_000_000


class TestToolVersionsUseRealModelIds:
    """Feature: Tool-version keys name models that actually exist.

    As an automation developer
    I want TOOL_VERSIONS keyed by published model IDs
    So that a model resolves to the tool version it supports rather
    than silently falling through to the newest one

    Two keys carried invented dates: claude-opus-4-5-20250620 and
    claude-sonnet-4-5-20250514. The published IDs are 20251101 and
    20250929. A real Sonnet 4.5 call therefore matched no prefix and
    received computer_20251124 instead of its own tool version.
    """

    def test_dated_keys_are_published_model_ids(self):
        """
        Scenario: A key pins a specific generation
        Given every dated key in TOOL_VERSIONS
        When checked against the verified pricing table
        Then each names a model that exists
        """
        dated = [k for k in TOOL_VERSIONS if k.count("-") >= 4]
        unknown = [k for k in dated if k not in PRICING]
        assert not unknown, f"TOOL_VERSIONS names nonexistent models: {unknown}"

    def test_sonnet_45_resolves_to_its_own_tool_version(self):
        """
        Scenario: Sonnet 4.5 requests a tool version
        Given the published ID claude-sonnet-4-5-20250929
        When the tool version is resolved
        Then it is 20250124, not the newest version
        """
        assert resolve_tool_version("claude-sonnet-4-5-20250929") == "20250124"

    def test_unknown_model_still_gets_the_newest_tools(self):
        """
        Scenario: A model ships that this table does not list
        Given an unrecognized model ID
        When the tool version is resolved
        Then it falls back to the newest version

        The fallback is deliberate and stays. New models get new tools.
        """
        assert resolve_tool_version("claude-opus-5") == "20251124"


class TestExecuteToolErrorPaths:
    """Feature: tool failures come back as is_error results."""

    def test_bash_timeout_is_flagged_as_an_error(self, monkeypatch):
        """
        Scenario: A bash command runs past 30 seconds
        Given subprocess.run raises TimeoutExpired
        When _execute_tool runs the command
        Then the result is an error that names the timeout
        """

        def time_out(cmd, **kwargs):
            raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

        monkeypatch.setattr("phantom.loop.subprocess.run", time_out)
        result = _execute_tool(
            "bash", {"command": "sleep 99"}, "id", MagicMock(spec=DisplayToolkit)
        )
        assert result["is_error"] is True
        assert result["content"] == "Command timed out after 30s"

    def test_bash_that_cannot_start_is_flagged_as_an_error(self, monkeypatch):
        """
        Scenario: bash itself cannot be launched
        Given subprocess.run raises OSError (no bash on PATH, fd exhaustion)
        When _execute_tool runs the command
        Then the loop gets an error tool result instead of a crash
        """

        def no_bash(cmd, **kwargs):
            raise FileNotFoundError(2, "No such file or directory", "bash")

        monkeypatch.setattr("phantom.loop.subprocess.run", no_bash)
        result = _execute_tool(
            "bash", {"command": "ls"}, "id", MagicMock(spec=DisplayToolkit)
        )
        assert result["is_error"] is True
        assert "No such file or directory" in result["content"]

    def test_failed_computer_action_skips_the_follow_up_screenshot(self):
        display = MagicMock(spec=DisplayToolkit)
        display.execute.return_value = ActionResult(success=False, error="no X")
        result = _execute_tool(
            "computer", {"action": "left_click", "coordinate": [1, 1]}, "id", display
        )
        display.take_screenshot.assert_not_called()
        assert result["is_error"] is True
        assert result["content"] == "no X"

    def test_view_without_path_errors(self):
        result = _handle_text_editor("id", {"command": "view"})
        assert result["is_error"] is True
        assert result["content"] == "path is required for view"

    def test_view_of_a_missing_file_returns_the_os_error(self, tmp_path):
        missing = tmp_path / "absent.txt"
        result = _handle_text_editor("id", {"command": "view", "path": str(missing)})
        assert result["is_error"] is True
        assert "absent.txt" in result["content"]


def _text_block(text):
    return SimpleNamespace(type="text", text=text, model_dump=lambda: {"type": "text"})


def _tool_block(block_id, action):
    return SimpleNamespace(
        type="tool_use",
        id=block_id,
        name="computer",
        input=action,
        model_dump=lambda: {"type": "tool_use", "id": block_id},
    )


def _response(*blocks):
    return SimpleNamespace(
        content=list(blocks),
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
    )


class TestRunLoop:
    """Feature: run_loop drives Claude and the display until a stop reason.

    anthropic.Anthropic is the external dependency and is replaced with a
    scripted client. The toolkit is a spec mock, so no input is sent.
    """

    def _run(self, monkeypatch, responses, **loop_kwargs):
        client = MagicMock()
        client.beta.messages.create.side_effect = list(responses)
        monkeypatch.setattr("phantom.loop.anthropic.Anthropic", lambda api_key: client)
        display = MagicMock(spec=DisplayToolkit)
        display.execute.return_value = ActionResult(success=True)
        display.take_screenshot.return_value = ActionResult(
            success=True, screenshot_b64="frame"
        )
        result = run_loop(
            "click the button",
            api_key="test-key",
            setup=LoopSetup(loop_config=LoopConfig(**loop_kwargs), toolkit=display),
        )
        return result, client, display

    def test_text_only_reply_completes_after_one_iteration(self, monkeypatch):
        result, client, display = self._run(
            monkeypatch, [_response(_text_block("All done"))]
        )
        assert result.stopped_reason == "completed"
        assert result.iterations == 1
        assert result.final_text == "All done"
        assert result.messages[0] == {"role": "user", "content": "click the button"}
        display.execute.assert_not_called()

    @pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
    def test_a_truncated_or_refused_reply_is_not_completed(self, monkeypatch, stop):
        """A text-only reply cut off or refused reports that, not completion."""
        response = _response(_text_block("I will now click"))
        response.stop_reason = stop
        result, _client, display = self._run(monkeypatch, [response])
        assert result.stopped_reason == stop
        display.execute.assert_not_called()

    def test_tool_use_then_text_runs_the_action_and_stops(self, monkeypatch):
        result, _client, display = self._run(
            monkeypatch,
            [
                _response(
                    _tool_block("t1", {"action": "left_click", "coordinate": [1, 2]})
                ),
                _response(_text_block("Clicked")),
            ],
        )
        assert result.stopped_reason == "completed"
        assert result.iterations == 2
        assert result.actions_taken == 1
        display.execute.assert_called_once_with(
            {"action": "left_click", "coordinate": [1, 2]}
        )
        assert result.messages[2]["content"][0]["tool_use_id"] == "t1"

    def test_api_error_stops_the_loop_and_keeps_progress(self, monkeypatch):
        """
        Scenario: the Messages API fails partway through a run
        Given one successful action, then a connection failure
        When run_loop reaches the failing call
        Then it stops with "api_error", names the cause, and keeps the
        messages and action count gathered before the failure
        """
        # The request is only stored on the exception. A stub avoids
        # pinning the HTTP library anthropic happens to vendor.
        request = MagicMock()
        result, _client, _display = self._run(
            monkeypatch,
            [
                _response(_tool_block("t1", {"action": "key", "text": "a"})),
                anthropic.APIConnectionError(request=request),
            ],
        )
        assert result.stopped_reason == "api_error"
        assert "APIConnectionError" in result.error
        assert result.actions_taken == 1
        assert result.iterations == 2
        assert result.cost_summary

    def test_loop_stops_at_max_iterations(self, monkeypatch):
        clicks = [
            _response(_tool_block(f"t{i}", {"action": "key", "text": f"k{i}"}))
            for i in range(2)
        ]
        result, _client, _display = self._run(
            monkeypatch, clicks, max_iterations=2, max_stuck=99
        )
        assert result.stopped_reason == "max_iterations"
        assert result.iterations == 2

    def test_identical_screenshots_stop_the_loop_as_stuck(self, monkeypatch):
        clicks = [
            _response(_tool_block(f"t{i}", {"action": "key", "text": "a"}))
            for i in range(5)
        ]
        result, _client, _display = self._run(monkeypatch, clicks, max_stuck=2)
        assert result.stopped_reason == "stuck"
        assert result.iterations < 5

    def test_max_stuck_one_does_not_abort_on_changing_screenshots(self, monkeypatch):
        """A first screenshot is not a repeat, so it cannot be stuck."""
        client = MagicMock()
        client.beta.messages.create.side_effect = [
            _response(_tool_block("t0", {"action": "key", "text": "a"})),
            _response(_tool_block("t1", {"action": "key", "text": "b"})),
            _response(_text_block("Done")),
        ]
        monkeypatch.setattr("phantom.loop.anthropic.Anthropic", lambda api_key: client)
        display = MagicMock(spec=DisplayToolkit)
        frames = [
            ActionResult(success=True, screenshot_b64=f"frame{i}") for i in range(10)
        ]
        display.execute.side_effect = frames[:5]
        display.take_screenshot.side_effect = frames[5:]
        result = run_loop(
            "type ab",
            api_key="test-key",
            setup=LoopSetup(loop_config=LoopConfig(max_stuck=1), toolkit=display),
        )
        assert result.stopped_reason == "completed"
        assert result.actions_taken == 2

    def test_system_prompt_and_thinking_budget_reach_the_api(self, monkeypatch):
        _result, client, _display = self._run(
            monkeypatch,
            [_response(_text_block("ok"))],
            system_prompt="Be careful",
            thinking_budget=1024,
        )
        kwargs = client.beta.messages.create.call_args.kwargs
        assert kwargs["system"] == "Be careful"
        assert kwargs["thinking"] == {"type": "enabled", "budget_tokens": 1024}

    def test_blocked_region_click_is_not_executed(self, monkeypatch):
        result, _client, display = self._run(
            monkeypatch,
            [
                _response(
                    _tool_block("t1", {"action": "left_click", "coordinate": [5, 5]})
                ),
                _response(_text_block("gave up")),
            ],
            blocked_regions=[(0, 0, 10, 10)],
        )
        display.execute.assert_not_called()
        assert result.actions_blocked == 1
        assert result.messages[2]["content"][0]["is_error"] is True


def test_stuck_abort_keeps_the_tool_results_in_history() -> None:
    """The abort returned before appending tool_results, leaving a tool_use
    with no tool_result: the history cannot be resent (PHA-5).
    """
    block = MagicMock()
    block.type = "tool_use"
    block.name = "computer"
    block.id = "stuck-1"
    block.input = {"action": "left_click", "coordinate": [5, 5]}
    response = MagicMock(content=[block], usage=None, stop_reason="tool_use")
    client = MagicMock()
    client.beta.messages.create.return_value = response
    tracker = MagicMock(stuck_count=3)
    tracker.record.return_value = True
    policy = MagicMock()
    policy.should_abort.return_value = True
    display = MagicMock(spec=DisplayToolkit)
    display.execute.return_value = ActionResult(success=True)
    display.take_screenshot.return_value = ActionResult(
        success=True, screenshot_b64="dGVzdA=="
    )
    ctx = _make_iteration_context(
        screenshot_tracker=tracker, stuck_policy=policy, display=display
    )
    messages: list = [{"role": "user", "content": "go"}]

    stop = _process_iteration(
        _make_iteration_config(),
        ctx,
        _ClientSetup(client=client, tools=[], beta_flag="b"),
        messages,
        LoopResult(),
    )

    assert stop == "stuck"
    assert messages[-1]["role"] == "user"
    assert messages[-1]["content"][0]["tool_use_id"] == "stuck-1"


def test_stuck_abort_answers_every_remaining_tool_use() -> None:
    """Blocks after the aborting one had no tool_result at all (PHA-5)."""
    blocks = []
    for block_id in ("stuck-1", "never-run"):
        block = MagicMock()
        block.type = "tool_use"
        block.name = "computer"
        block.id = block_id
        block.input = {"action": "left_click", "coordinate": [5, 5]}
        blocks.append(block)
    client = MagicMock()
    client.beta.messages.create.return_value = MagicMock(
        content=blocks, usage=None, stop_reason="tool_use"
    )
    tracker = MagicMock(stuck_count=3)
    tracker.record.return_value = True
    policy = MagicMock()
    policy.should_abort.return_value = True
    display = MagicMock(spec=DisplayToolkit)
    display.execute.return_value = ActionResult(success=True)
    display.take_screenshot.return_value = ActionResult(
        success=True, screenshot_b64="dGVzdA=="
    )
    ctx = _make_iteration_context(
        screenshot_tracker=tracker, stuck_policy=policy, display=display
    )
    messages: list = [{"role": "user", "content": "go"}]

    _process_iteration(
        _make_iteration_config(),
        ctx,
        _ClientSetup(client=client, tools=[], beta_flag="b"),
        messages,
        LoopResult(),
    )

    answered = [r["tool_use_id"] for r in messages[-1]["content"]]
    assert answered == ["stuck-1", "never-run"]
    assert messages[-1]["content"][1]["is_error"] is True
    display.execute.assert_called_once()


def test_tool_result_carries_action_text() -> None:
    """A cursor_position answer reached the model as "Action completed" (PHA-2)."""
    result = ActionResult(success=True, metadata={"text": "X=10, Y=20"})
    formatted = _format_tool_result("id-1", result)
    assert formatted["content"] == [{"type": "text", "text": "X=10, Y=20"}]


class TestToolsetOnlyModelsAreRefused:
    """Feature: A model this loop cannot drive fails before the first call.

    As an automation developer
    I want a clear error when I pick a model that needs the toolset
    So that I learn which model to use instead of reading an API 400

    Fable 5.2, Mythos 5.2, Opus 5.5, Sonnet 5.5 and Haiku 5.5 accept
    computer use on the Claude API only through
    computer_toolset_20260801. The unknown-model fallback would hand
    them computer_20251124, which they reject. Their IDs also start with
    the IDs of models that do accept it ("claude-opus-5-5" begins with
    "claude-opus-5"), so a prefix entry for the older model would
    resolve the newer one wrongly.
    """

    def test_each_toolset_only_model_is_refused(self):
        for model in (
            "claude-fable-5-2",
            "claude-mythos-5-2",
            "claude-opus-5-5",
            "claude-sonnet-5-5",
            "claude-haiku-5-5",
        ):
            with pytest.raises(ValueError, match="computer_toolset_20260801"):
                resolve_tool_version(model)

    def test_previous_generation_still_resolves(self):
        for model in (
            "claude-fable-5-1",
            "claude-fable-5",
            "claude-opus-5",
            "claude-sonnet-5",
        ):
            assert resolve_tool_version(model) == "20251124"
