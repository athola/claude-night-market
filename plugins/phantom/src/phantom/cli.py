"""CLI entry point for phantom computer use.

Usage:
    uv run python -m phantom.cli "Open Firefox and search for cats"
    uv run python -m phantom.cli --provider openai-compatible \
        --base-url http://localhost:11434/v1 --model qwen2.5vl "..."
    uv run python -m phantom.cli --check  # check environment
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import Any

from phantom.display import DisplayConfig, check_display_environment
from phantom.loop import LoopConfig, LoopHooks, LoopSetup, run_loop
from phantom.providers import PROVIDERS


def _api_key(provider: str) -> str | None:
    """Read the key for ``provider``; None when a required key is missing.

    Anthropic always needs ANTHROPIC_API_KEY. An OpenAI-compatible server
    reads PHANTOM_API_KEY, then OPENAI_API_KEY, and may take none at all
    (a local Ollama or vLLM server), so an empty key is allowed there.
    """
    if provider == "anthropic":
        return os.environ.get("ANTHROPIC_API_KEY", "") or None
    return os.environ.get("PHANTOM_API_KEY") or os.environ.get("OPENAI_API_KEY", "")


def check_environment() -> bool:
    """Print display environment diagnostics; return whether all tools exist."""
    info = check_display_environment()
    print("Display Environment Check")
    print("=" * 40)
    print(f"  DISPLAY:         {info['display'] or '(not set)'}")
    print(f"  WAYLAND_DISPLAY: {info['wayland_display'] or '(not set)'}")
    print(f"  Has display:     {info['has_display']}")
    print()
    print("Tools:")
    for tool, available in info["tools"].items():
        status = "OK" if available else "MISSING"
        print(f"  {tool:15s} {status}")
    print()
    if info["all_tools_available"]:
        print("All required tools are available.")
    else:
        print("Some tools are missing. Install with:")
        print("  sudo apt install xdotool scrot xclip")
    return bool(info["all_tools_available"])


def run_task(args: argparse.Namespace) -> None:
    """Run a computer use task."""
    api_key = _api_key(args.provider)
    if api_key is None:
        print("Error: ANTHROPIC_API_KEY environment variable not set")
        sys.exit(1)
    if args.provider != "anthropic" and args.model == LoopConfig.model:
        # The default names a Claude model; another provider needs its own.
        print(f"Error: --provider {args.provider} needs --model")
        sys.exit(1)

    task = " ".join(args.task)
    if not task:
        print("Error: No task provided")
        sys.exit(1)

    display_config = DisplayConfig(
        width=args.width,
        height=args.height,
    )
    loop_config = LoopConfig(
        model=args.model,
        provider=args.provider,
        base_url=args.base_url,
        max_iterations=args.max_iterations,
        max_tokens=args.max_tokens,
        thinking_budget=args.thinking_budget,
        system_prompt=args.system_prompt,
        budget_usd=args.budget_usd,
        include_bash=not args.no_bash,
        include_text_editor=not args.no_editor,
    )

    def on_action(action_type: str, action: dict[str, Any]) -> None:
        if not args.quiet:
            print(f"  Action: {action_type}", flush=True)

    print(f"Task: {task}")
    print(f"Model: {loop_config.model} ({loop_config.provider})")
    print(f"Max iterations: {loop_config.max_iterations}")
    print()

    result = run_loop(
        task=task,
        api_key=api_key,
        setup=LoopSetup(loop_config=loop_config, display_config=display_config),
        hooks=LoopHooks(
            on_action=on_action,
            confirm_callback=_ask_before_acting if args.confirm else None,
        ),
    )

    print()
    print(f"Completed in {result.iterations} iterations")
    print(f"Actions taken: {result.actions_taken}")
    print(f"Stop reason: {result.stopped_reason}")
    if result.error:
        print(f"Error: {result.error}")
    if result.final_text:
        print()
        print("Response:")
        print(result.final_text)
    if result.stopped_reason != "completed":
        sys.exit(1)


_PROMPT_FIELD_LIMIT = 200


def _prompt_field(key: str, value: Any) -> str:
    """Render one action field for the prompt, printing a long one in full.

    ``type`` text runs to 4096 characters. Cutting it at the limit hid
    whatever followed the cut, such as a command after 300 characters of
    filler, so a long field is printed whole before the question.
    """
    text = repr(value) if isinstance(value, str) else str(value)
    if len(text) <= _PROMPT_FIELD_LIMIT:
        return f"{key}={text}"
    print(f"{key} ({len(text)} characters):\n{text}")
    return f"{key}={text[:_PROMPT_FIELD_LIMIT]}... (shown in full above)"


def _ask_before_acting(action: dict[str, Any]) -> bool:
    """Show the action and run it only on an explicit yes.

    A closed stdin (a piped or `< /dev/null` run) is a reply of no.
    """
    # Every field the action carries: "Run type?" alone hid the text to be
    # typed and the coordinates to be clicked, so a yes approved the unseen.
    details = ", ".join(
        _prompt_field(key, value) for key, value in action.items() if key != "action"
    )
    label = action.get("action", action)
    try:
        reply = input(f"Run {label}({details})? [y/N] ")
    except EOFError:
        return False
    return reply.strip().lower().startswith("y")


def build_parser() -> argparse.ArgumentParser:
    """Return the CLI argument parser.

    Split out of ``main`` so the argument contract can be asserted
    without running the program. It was not testable before, which is
    how ``--model`` kept a default the library had already moved off.
    """
    parser = argparse.ArgumentParser(
        description="Phantom: computer use with any vision model",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check display environment and exit",
    )
    parser.add_argument(
        "--model",
        # Read from LoopConfig rather than repeated here. Two literals
        # for one default is what let the CLI keep Sonnet 4.6 after the
        # library moved to Sonnet 5, so a run's model depended on which
        # entry point it came through.
        default=LoopConfig.model,
        help=f"Model to use (default: {LoopConfig.model})",
    )
    parser.add_argument(
        "--provider",
        choices=PROVIDERS,
        default=LoopConfig.provider,
        help=(
            "Model API: anthropic, or openai-compatible for any Chat "
            "Completions endpoint with function calls and images"
        ),
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="API base URL, such as http://localhost:11434/v1 for Ollama",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=1920,
        help="Display width in pixels",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=1080,
        help="Display height in pixels",
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=15,
        help="Maximum agent loop iterations",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=4096,
        help="Max tokens per API response",
    )
    parser.add_argument(
        "--thinking-budget",
        type=int,
        default=None,
        help="Token budget for thinking (optional)",
    )
    parser.add_argument(
        "--system-prompt",
        default=None,
        help="Custom system prompt",
    )
    parser.add_argument(
        "--budget-usd",
        type=float,
        default=None,
        help="Stop the run once its estimated API cost exceeds this many dollars",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Ask before each action; anything but y rejects it",
    )
    parser.add_argument(
        "--no-bash",
        action="store_true",
        help="Do not give the model the shell tool",
    )
    parser.add_argument(
        "--no-editor",
        action="store_true",
        help="Do not give the model the file editor tool",
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="Suppress action output",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable debug logging",
    )
    parser.add_argument(
        "task",
        nargs="*",
        help="Task description for the model",
    )

    return parser


def main(argv: list[str] | None = None) -> None:
    """Parse arguments and dispatch."""
    parser = build_parser()
    args = parser.parse_args(argv)
    # The API rejects budget_tokens >= max_tokens. Failing here names the
    # two flags instead of returning an API error mid-run.
    if args.thinking_budget is not None and args.thinking_budget >= args.max_tokens:
        parser.error("--thinking-budget must be smaller than --max-tokens")

    if args.verbose:
        logging.basicConfig(level=logging.DEBUG)

    if args.check:
        if not check_environment():
            sys.exit(1)
        return

    if not args.task:
        parser.print_help()
        sys.exit(1)

    run_task(args)


if __name__ == "__main__":
    main()
