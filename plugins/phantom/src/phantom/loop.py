"""Agent loop for computer use interactions.

Manages the conversation cycle between a vision model and the display
toolkit: send screenshots, receive actions, execute them, repeat. The
model sits behind a provider (see ``phantom.providers``): Anthropic's
computer-use API, or any OpenAI-compatible Chat Completions endpoint.
"""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import anthropic

from phantom.cost import CostTracker
from phantom.display import ActionResult, DisplayConfig, DisplayToolkit
from phantom.providers import InvalidToolUse, ProviderError, make_client
from phantom.safety import ActionFilter, ConfirmationGate, no_confirm
from phantom.stuck import ScreenshotTracker, StuckPolicy

logger = logging.getLogger(__name__)

__all__ = ["LoopConfig", "LoopHooks", "LoopResult", "LoopSetup", "run_loop"]


def _extract_screenshot_b64(tool_result: dict) -> str | None:
    """Extract base64 screenshot data from a tool result."""
    for item in tool_result.get("content", []):
        if isinstance(item, dict) and item.get("type") == "image":
            return item.get("source", {}).get("data") or None
    return None


# Model-to-tool-version mapping
TOOL_VERSIONS = {
    "claude-opus-4-6": "20251124",
    "claude-sonnet-4-6": "20251124",
    "claude-opus-4-5-20251101": "20251124",
    "claude-sonnet-4-5-20250929": "20250124",
    "claude-haiku-4-5-20251001": "20250124",
}

BETA_FLAGS = {
    "20251124": "computer-use-2025-11-24",
    "20250124": "computer-use-2025-01-24",
}

# Latest tool versions for each component
LATEST_TOOL_VERSIONS = {
    "20251124": {
        "computer": "computer_20251124",
        "text_editor": "text_editor_20250728",
        "bash": "bash_20250124",
    },
    "20250124": {
        "computer": "computer_20250124",
        "text_editor": "text_editor_20250124",
        "bash": "bash_20250124",
    },
}


# Models that accept computer use on the Claude API only through
# computer_toolset_20260801, which this loop does not build yet. Checked
# before TOOL_VERSIONS because their IDs extend the IDs of models that do
# accept computer_20251124: "claude-opus-5-5" starts with "claude-opus-5".
TOOLSET_ONLY_MODELS = (
    "claude-fable-5-2",
    "claude-mythos-5-2",
    "claude-opus-5-5",
    "claude-sonnet-5-5",
    "claude-haiku-5-5",
)


def resolve_tool_version(model: str) -> str:
    """Get the correct tool version for a model.

    Falls back to the latest version if the model is unknown. Raises
    ValueError for a model that needs the computer-use toolset, because
    the fallback would send it a tool version it rejects.
    """
    if model.startswith(TOOLSET_ONLY_MODELS):
        raise ValueError(
            f"{model} accepts computer use only through "
            "computer_toolset_20260801, which this loop does not support "
            "yet. Use claude-sonnet-5 or claude-opus-5."
        )
    for prefix, version in TOOL_VERSIONS.items():
        if model.startswith(prefix):
            return version
    return "20251124"


def get_beta_flag(tool_version: str) -> str:
    """Get the beta flag for a tool version."""
    return BETA_FLAGS.get(tool_version, "computer-use-2025-11-24")


@dataclass
class LoopConfig:
    """Configuration for the agent loop.

    Raises ValueError for a ``base_url`` that is not an http(s) URL, and
    for a provider other than Anthropic with no model of its own or with a
    ``thinking_budget``, which only Anthropic's API takes.
    """

    model: str = "claude-sonnet-5"
    #: "anthropic" or "openai-compatible"; see phantom.providers.
    provider: str = "anthropic"
    #: API base URL. None means the provider's default endpoint.
    base_url: str | None = None
    max_tokens: int = 4096
    max_iterations: int = 15
    thinking_budget: int | None = None
    system_prompt: str | None = None
    include_bash: bool = True
    include_text_editor: bool = True
    enable_zoom: bool = False
    # Safety: blocked screen regions [(x1,y1,x2,y2), ...]
    blocked_regions: list[tuple[int, int, int, int]] = field(
        default_factory=list,
    )
    # Stuck detection: abort after N identical screenshots
    max_stuck: int = 3
    # Budget: max USD to spend (None = unlimited)
    budget_usd: float | None = None

    def __post_init__(self) -> None:
        if self.base_url is not None:
            url = urlsplit(self.base_url)
            if url.scheme not in ("http", "https") or not url.hostname:
                raise ValueError(
                    f"The base URL must start with http:// or https:// and "
                    f"name a host, got {self.base_url!r}"
                )
        if self.provider == "anthropic":
            return
        # The default names a Claude model.
        if self.model == LoopConfig.model:
            raise ValueError(f"Provider {self.provider} needs its own model (--model)")
        if self.thinking_budget is not None:
            raise ValueError(
                f"Provider {self.provider} takes no thinking budget (--thinking-budget)"
            )


#: API stop reasons that end a turn without finishing the task.
_UNFINISHED_STOPS = ("max_tokens", "refusal")


@dataclass
class LoopResult:
    """Result of a complete agent loop run."""

    messages: list[dict[str, Any]] = field(default_factory=list)
    iterations: int = 0
    final_text: str = ""
    actions_taken: int = 0
    actions_blocked: int = 0
    stopped_reason: str = ""
    cost_summary: str = ""
    error: str = ""


def _tool_version(config: LoopConfig) -> str:
    """Return the Anthropic tool version for ``config``.

    Other providers receive the tools as plain functions, which carry no
    version, so the model check does not apply to them.
    """
    if config.provider == "anthropic":
        return resolve_tool_version(config.model)
    return "20251124"


def build_tools(
    config: LoopConfig,
    display: DisplayConfig,
) -> list[dict[str, Any]]:
    """Build the tools list for the API request."""
    tool_version = _tool_version(config)
    versions = LATEST_TOOL_VERSIONS.get(tool_version, LATEST_TOOL_VERSIONS["20251124"])

    computer_tool: dict[str, Any] = {
        "type": versions["computer"],
        "name": "computer",
        "display_width_px": display.width,
        "display_height_px": display.height,
        "display_number": display.display_number,
    }
    if config.enable_zoom and tool_version == "20251124":
        computer_tool["enable_zoom"] = True

    tools: list[dict[str, Any]] = [computer_tool]

    if config.include_text_editor:
        tools.append(
            {
                "type": versions["text_editor"],
                "name": "str_replace_based_edit_tool",
            }
        )

    if config.include_bash:
        tools.append(
            {
                "type": versions["bash"],
                "name": "bash",
            }
        )

    return tools


def _tool_result(
    tool_use_id: str,
    content: str | list[dict[str, Any]],
    is_error: bool = False,
) -> dict[str, Any]:
    """Build a ``tool_result`` block, flagging ``is_error`` only when set."""
    result: dict[str, Any] = {
        "type": "tool_result",
        "tool_use_id": tool_use_id,
        "content": content,
    }
    if is_error:
        result["is_error"] = True
    return result


@dataclass
class LoopHooks:
    """Optional user callbacks threaded through the loop."""

    on_action: Callable[[str, dict[str, Any]], None] | None = None
    on_screenshot: Callable[[str], None] | None = None
    confirm_callback: Callable[[dict[str, Any]], bool] | None = None


@dataclass
class LoopSetup:
    """Optional configuration and toolkit overrides for ``run_loop``."""

    loop_config: LoopConfig | None = None
    display_config: DisplayConfig | None = None
    toolkit: DisplayToolkit | None = None


@dataclass
class _ClientSetup:
    """Provider client and per-run tool wiring."""

    client: Any
    tools: list[dict[str, Any]]
    beta_flag: str


@dataclass(frozen=True)
class _IterationConfig:
    """Immutable configuration shared across a run's iterations.

    Kept separate from the mutable trackers in ``_IterationContext`` so the
    two concerns no longer share one bag: only ``_process_iteration`` reads
    config, while ``_run_tool_block`` touches trackers alone.
    """

    loop_config: LoopConfig
    display_config: DisplayConfig


@dataclass
class _IterationContext:
    """Mutable collaborators shared across a single agent-loop iteration."""

    cost_tracker: CostTracker
    action_filter: ActionFilter
    gate: ConfirmationGate
    display: DisplayToolkit
    screenshot_tracker: ScreenshotTracker
    stuck_policy: StuckPolicy
    hooks: LoopHooks


def _run_tool_block(
    block: Any,
    ctx: _IterationContext,
    result: LoopResult,
) -> tuple[dict[str, Any] | None, bool]:
    """Process one block from the assistant response.

    Returns ``(tool_result, abort_for_stuck)``. ``tool_result`` is None
    when the block produced no result (e.g. text blocks). ``abort_for_stuck``
    is True when stuck detection has tripped and the loop should return
    immediately.
    """
    if block.type == "text":
        result.final_text = block.text
        return None, False
    if block.type != "tool_use":
        return None, False
    if isinstance(block, InvalidToolUse):
        return _tool_result(block.id, block.error, is_error=True), False

    # Every tool passes both gates. Only ``computer`` carries coordinates,
    # so the region filter is a no-op for bash and the editor; the
    # confirmation gate is not, and a caller who supplied a callback has
    # asked to approve shell commands and file writes as much as clicks.
    if not ctx.action_filter.is_allowed(block.input):
        result.actions_blocked += 1
        return (
            _tool_result(block.id, "Action blocked: restricted region", is_error=True),
            False,
        )
    if not ctx.gate.check(block.input):
        result.actions_blocked += 1
        return (
            _tool_result(
                block.id, "Action rejected by confirmation gate", is_error=True
            ),
            False,
        )

    result.actions_taken += 1
    tool_result = _execute_tool(
        block.name,
        block.input,
        block.id,
        ctx.display,
        ctx.hooks,
    )

    if block.name == "computer":
        b64 = _extract_screenshot_b64(tool_result)
        if b64:
            is_stuck = ctx.screenshot_tracker.record(b64)
            if is_stuck:
                logger.warning(
                    "Stuck detected: %d consecutive identical screenshots",
                    ctx.screenshot_tracker.identical_run,
                )
                if ctx.stuck_policy.should_abort(ctx.screenshot_tracker.stuck_count):
                    return tool_result, True

    return tool_result, False


def _process_iteration(
    cfg: _IterationConfig,
    ctx: _IterationContext,
    client_setup: _ClientSetup,
    messages: list[dict[str, Any]],
    result: LoopResult,
) -> str | None:
    """Run one iteration of the agent loop.

    Returns a stop-reason string when the loop must halt, or None to
    continue. Mutates ``messages`` and ``result`` in place.
    """
    if ctx.cost_tracker.budget_exceeded:
        logger.warning("Budget exceeded: %s", ctx.cost_tracker.summary())
        if ctx.cost_tracker.usage_missing:
            result.error = (
                "The provider reported no token usage, so the budget cannot be checked"
            )
        return "budget_exceeded"

    loop_config = cfg.loop_config
    kwargs: dict[str, Any] = {
        "model": loop_config.model,
        "max_tokens": loop_config.max_tokens,
        "messages": messages,
        "tools": client_setup.tools,
        "betas": [client_setup.beta_flag],
    }
    if loop_config.system_prompt:
        kwargs["system"] = loop_config.system_prompt
    if loop_config.thinking_budget:
        kwargs["thinking"] = {
            "type": "enabled",
            "budget_tokens": loop_config.thinking_budget,
        }

    try:
        response = client_setup.client.beta.messages.create(**kwargs)
    except (anthropic.APIError, ProviderError) as e:
        # The network boundary. Rate limits, auth failures and dropped
        # connections all subclass APIError. Stopping here keeps the
        # messages, action count and cost gathered so far, which a raise
        # out of run_loop would throw away.
        result.error = f"{type(e).__name__}: {e}"
        logger.error("API error in agent loop: %s", result.error)
        return "api_error"

    # input_tokens already counts the screenshots sent in this request,
    # so no screenshot estimate is added on top of reported usage.
    usage = getattr(response, "usage", None)
    if usage is None:
        ctx.cost_tracker.usage_missing = True
    ctx.cost_tracker.record(
        input_tokens=getattr(usage, "input_tokens", 0) if usage else 0,
        output_tokens=getattr(usage, "output_tokens", 0) if usage else 0,
    )

    response_content = response.content
    messages.append(
        {
            "role": "assistant",
            "content": [_block_to_dict(b) for b in response_content],
        }
    )

    tool_results: list[dict[str, Any]] = []
    for index, block in enumerate(response_content):
        tool_result, abort_stuck = _run_tool_block(block, ctx, result)
        if tool_result is not None:
            tool_results.append(tool_result)
        if abort_stuck:
            # Every tool_use needs a tool_result or the history cannot be
            # resent: keep the one that tripped the abort, and answer the
            # blocks after it without running them.
            tool_results.extend(
                _tool_result(
                    later.id,
                    "Not run: the loop stopped on a stuck screen.",
                    is_error=True,
                )
                for later in response_content[index + 1 :]
                if getattr(later, "type", None) == "tool_use"
            )
            messages.append({"role": "user", "content": tool_results})
            return "stuck"

    if not tool_results:
        # A text-only reply cut off at max_tokens, or a refusal, is not a
        # finished task; report it so an unattended caller can tell.
        stop = getattr(response, "stop_reason", None)
        if stop in _UNFINISHED_STOPS:
            return str(stop)
        return "completed"

    messages.append({"role": "user", "content": tool_results})
    return None


def run_loop(
    task: str,
    api_key: str,
    setup: LoopSetup | None = None,
    hooks: LoopHooks | None = None,
) -> LoopResult:
    """Run the computer use agent loop synchronously.

    Args:
        task: The user's task description.
        api_key: API key for the configured provider. May be empty for
            a local OpenAI-compatible server that takes none.
        setup: Optional loop/display configuration and toolkit overrides.
        hooks: Optional callbacks (on_action, on_screenshot, confirm_callback).

    Returns:
        LoopResult with conversation history and stats.
    """
    setup = setup or LoopSetup()
    hooks = hooks or LoopHooks()
    config = setup.loop_config or LoopConfig()
    d_config = setup.display_config or DisplayConfig()
    display = setup.toolkit or DisplayToolkit(config=d_config)

    action_filter = ActionFilter(blocked_regions=config.blocked_regions)
    gate = ConfirmationGate(callback=hooks.confirm_callback or no_confirm)
    screenshot_tracker = ScreenshotTracker()
    stuck_policy = StuckPolicy(max_stuck=config.max_stuck)
    cost_tracker = CostTracker(
        model=config.model,
        budget_usd=config.budget_usd,
    )

    client = make_client(config.provider, api_key, config.base_url)
    tools = build_tools(config, d_config)
    beta_flag = get_beta_flag(_tool_version(config))

    iter_config = _IterationConfig(loop_config=config, display_config=d_config)
    ctx = _IterationContext(
        cost_tracker=cost_tracker,
        action_filter=action_filter,
        gate=gate,
        display=display,
        screenshot_tracker=screenshot_tracker,
        stuck_policy=stuck_policy,
        hooks=hooks,
    )
    client_setup = _ClientSetup(client=client, tools=tools, beta_flag=beta_flag)

    messages: list[dict[str, Any]] = [{"role": "user", "content": task}]
    result = LoopResult(stopped_reason="max_iterations")

    for iteration in range(config.max_iterations):
        result.iterations = iteration + 1
        logger.info("Iteration %d/%d", iteration + 1, config.max_iterations)

        stop_reason = _process_iteration(
            iter_config, ctx, client_setup, messages, result
        )
        if stop_reason is not None:
            result.stopped_reason = stop_reason
            break

    result.messages = messages
    result.cost_summary = cost_tracker.summary()
    return result


def _execute_tool(
    name: str,
    tool_input: dict[str, Any],
    tool_use_id: str,
    display: DisplayToolkit,
    hooks: LoopHooks | None = None,
) -> dict[str, Any]:
    """Execute a single tool and format the result for the model."""
    hooks = hooks or LoopHooks()
    on_action = hooks.on_action
    on_screenshot = hooks.on_screenshot
    logger.debug("Executing tool: %s with input: %s", name, tool_input)

    if name == "computer":
        if on_action:
            on_action(tool_input.get("action", ""), tool_input)

        action_result = display.execute(tool_input)

        # Show the model the result of an action. These two return their own image.
        captures = ("screenshot", "zoom")
        if tool_input.get("action") not in captures and action_result.success:
            screenshot = display.take_screenshot()
            if screenshot.success and screenshot.screenshot_b64:
                action_result.screenshot_b64 = screenshot.screenshot_b64

        return _format_tool_result(tool_use_id, action_result, on_screenshot)

    elif name == "bash":
        # Execute bash command. shell=True is intentional here:
        # the computer-use design has the model send arbitrary
        # shell commands. Security relies on sandboxing (Docker/VM),
        # not command sanitization. See Anthropic's reference impl.
        command = tool_input.get("command", "")
        try:
            proc = subprocess.run(
                ["bash", "-c", command],
                capture_output=True,
                text=True,
                errors="replace",
                timeout=30,
            )
            output = proc.stdout
            if proc.stderr:
                output += f"\nSTDERR:\n{proc.stderr}"
            # proc.returncode was never read, so a command that failed
            # quietly returned "(no output)" with no is_error flag, which
            # is indistinguishable from one that succeeded quietly. The
            # autonomous loop then proceeds on a failed step. The
            # TimeoutExpired branch below has always set is_error.
            failed = proc.returncode != 0
            if failed and not output.strip():
                output = f"Command exited {proc.returncode} with no output"
            return _tool_result(tool_use_id, output or "(no output)", is_error=failed)
        except subprocess.TimeoutExpired:
            return _tool_result(
                tool_use_id, "Command timed out after 30s", is_error=True
            )
        except (OSError, ValueError) as e:
            # ValueError: the command holds a NUL or a lone surrogate.
            return _tool_result(
                tool_use_id, f"Could not run the command: {e}", is_error=True
            )

    elif name == "str_replace_based_edit_tool":
        # Text editor - delegate to a simple file operation
        return _handle_text_editor(tool_use_id, tool_input)

    else:
        return _tool_result(tool_use_id, f"Unknown tool: {name}", is_error=True)


def _format_tool_result(
    tool_use_id: str,
    result: ActionResult,
    on_screenshot: Callable | None = None,
) -> dict[str, Any]:
    """Format an ActionResult as a tool_result block."""
    if not result.success:
        return _tool_result(tool_use_id, result.error or "Action failed", is_error=True)

    content: list[dict[str, Any]] = []

    if result.screenshot_b64:
        if on_screenshot:
            on_screenshot(result.screenshot_b64)
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": result.screenshot_b64,
                },
            }
        )

    if result.metadata.get("text"):
        content.append({"type": "text", "text": str(result.metadata["text"])})
    if not content:
        content.append({"type": "text", "text": "Action completed"})

    return _tool_result(tool_use_id, content)


def _run_editor_command(
    tool_use_id: str,
    command: str,
    path: str,
    tool_input: dict[str, Any],
) -> dict[str, Any]:
    """Execute a single text-editor command and return its result block."""
    if command == "view":
        if not path:
            return _tool_result(tool_use_id, "path is required for view", is_error=True)
        return _tool_result(tool_use_id, Path(path).read_text())

    if command == "create":
        file_text = tool_input.get("file_text", "")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(file_text)
        return _tool_result(tool_use_id, f"Created {path}")

    if command == "str_replace":
        old_str = tool_input.get("old_str", "")
        new_str = tool_input.get("new_str", "")
        text = Path(path).read_text()
        occurrences = text.count(old_str)
        if occurrences == 0:
            return _tool_result(tool_use_id, "old_str not found in file", is_error=True)
        if occurrences > 1:
            return _tool_result(
                tool_use_id,
                f"old_str occurs {occurrences} times in file; it must be unique",
                is_error=True,
            )
        Path(path).write_text(text.replace(old_str, new_str, 1))
        return _tool_result(tool_use_id, f"Replaced in {path}")

    return _tool_result(
        tool_use_id, f"Unknown editor command: {command}", is_error=True
    )


def _handle_text_editor(
    tool_use_id: str,
    tool_input: dict[str, Any],
) -> dict[str, Any]:
    """Handle text editor tool operations."""
    command = tool_input.get("command", "")
    path = tool_input.get("path", "")

    try:
        return _run_editor_command(tool_use_id, command, path, tool_input)
    except Exception as e:
        return _tool_result(tool_use_id, str(e), is_error=True)


def _block_to_dict(block: Any) -> dict[str, Any]:
    """Convert an API response block to a serializable dict."""
    if hasattr(block, "model_dump"):
        result: dict[str, Any] = block.model_dump()
        return result
    if hasattr(block, "to_dict"):
        result = block.to_dict()
        return result
    # Fallback for simple types
    return {"type": getattr(block, "type", "unknown")}
