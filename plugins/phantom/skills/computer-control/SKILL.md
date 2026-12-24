---
name: computer-control
description: Automates desktop GUI workflows through the computer use API with screenshots. Use when scripting GUI interactions.
alwaysApply: false
---
# Computer Control Skill

Use a vision model to see and control desktop environments
through screenshots and mouse/keyboard actions. The model can be
Anthropic's computer-use API or any OpenAI-compatible endpoint
that takes function calls and images (OpenAI, OpenRouter, vLLM,
a local Ollama).

## When To Use

- Automating GUI-based workflows that lack CLI alternatives
- Testing web applications through visual interaction
- Filling forms, navigating menus, or interacting with desktop apps
- Building automation pipelines that need visual verification

## When NOT To Use

- Tasks achievable through CLI or API (no GUI needed)
- Browser automation better served by Playwright or CDP

> **Why this stays opt-in.** Per
> [docs/inclusive-defaults.md][inc] (TRUE-exception
> category 4), Computer Use takes screenshots and
> synthesizes keyboard/mouse input: cross-process side
> effects that must always be explicitly invoked, never
> default-on.

[inc]: ../../../../docs/inclusive-defaults.md

## Architecture

The computer use system has three layers:

1. **Display Toolkit** (`phantom.display`) - executes OS-level
   actions via xdotool/scrot on the real or virtual display
2. **Agent Loop** (`phantom.loop`) - manages the conversation
   cycle between the model provider and the display toolkit
   (`phantom.providers` picks the provider)
3. **CLI** (`phantom.cli`) - command-line interface for running
   tasks or checking environment readiness

```
User Task
    |
    v
Agent Loop  <---->  Provider (Anthropic or OpenAI-compatible)
    |                   |
    v                   v
Display Toolkit    tool_use responses
    |              (click, type, screenshot)
    v
OS Commands (xdotool, scrot)
    |
    v
Display (X11 / Xvfb / WSLg)
```

## Quick Start

### Check environment

```bash
cd plugins/phantom
uv run python -m phantom.cli --check
```

### Run a task

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
uv run python -m phantom.cli "Open Firefox and search for cats"
```

On another model, name the provider, endpoint and model. The key
comes from `PHANTOM_API_KEY`, and a local server may need none.
`OPENAI_API_KEY` is read only for `https://api.openai.com`, which is
the endpoint when `--base-url` is left out:

```bash
uv run python -m phantom.cli --provider openai-compatible \
  --base-url http://localhost:11434/v1 --model qwen3-vl \
  "Open Firefox and search for cats"
```

The OpenAI-compatible provider sends the computer, shell and editor
tools as plain functions and returns each screenshot as an image in
a user message. It needs a model that handles both function calls
and images: on Ollama, one whose page is tagged both `vision` and
`tools`.

A request that meets a rate limit (429) or a server error is tried
twice more. It waits as long as `Retry-After` asks, and a wait over 60
seconds ends the run instead.

The cost estimate prices unknown models at the highest rate in
`phantom.cost`, so `--budget-usd` stops early rather than late on them.
With a budget set, a reply that reports no token `usage` stops the run
before the next request, because its cost is unknown.

`--confirm` asks before each action and runs it only on a reply that
starts with `y` or `Y`. Any other reply, or a closed stdin, rejects it.
`--budget-usd 0.50` stops the run with `budget_exceeded` once its
estimated API cost passes that many dollars. `--no-bash` and
`--no-editor` withhold the shell and file editor tools, which are on by
default.

The run exits 0 only when it stops with `completed`. Every other stop
reason exits 1, because the task did not finish:

| Stop reason | Cause |
|-------------|-------|
| `api_error` | An API call failed, or its reply was malformed or empty. The cause is printed, and is on `LoopResult.error` in Python |
| `max_tokens` | A reply was cut off at the output limit |
| `refusal` | The model refused |
| `stuck` | Consecutive screenshots stayed identical |
| `budget_exceeded` | The estimated cost passed `--budget-usd`, or a reply reported no token usage to check it with |
| `max_iterations` | The iteration cap was reached |

### Use in Python

```python
from phantom.display import DisplayConfig
from phantom.loop import LoopConfig, LoopHooks, LoopSetup, run_loop


def approve(action: dict) -> bool:
    try:
        reply = input(f"Run {action.get('action')}? [y/N] ")
    except EOFError:  # closed stdin is a no
        return False
    return reply.strip().lower().startswith("y")


result = run_loop(
    task="Take a screenshot of the desktop",
    api_key="sk-ant-...",
    setup=LoopSetup(
        loop_config=LoopConfig(
            model="claude-sonnet-5",
            max_iterations=10,
            budget_usd=0.50,
        ),
        display_config=DisplayConfig(width=1920, height=1080),
    ),
    hooks=LoopHooks(confirm_callback=approve),
)

print(f"Done in {result.iterations} iterations")
print(result.final_text)
```

## Anthropic Tool Versions

This table applies to `provider="anthropic"` only. Other providers
receive the tools as unversioned functions.

| Model | Tool Version | Beta Flag |
|-------|-------------|-----------|
| Fable 5.1 and 5, Opus 5, Sonnet 5, Opus 4.8 to 4.5, Sonnet 4.6 | `computer_20251124` | `computer-use-2025-11-24` |
| Sonnet 4.5, Haiku 4.5, older | `computer_20250124` | `computer-use-2025-01-24` |
| Fable 5.2, Opus 5.5, Sonnet 5.5, Haiku 5.5 | `computer_toolset_20260801` | none |

The `resolve_tool_version()` function handles this mapping
automatically based on the model name. It refuses the last row with a
`ValueError`: those models reject `computer_20251124` on the Claude
API, and this loop does not build the toolset yet. That is why the
default stays on `claude-sonnet-5`, the newest Sonnet the loop can
drive.

## Available Actions

**All versions:**
- `screenshot` - capture display
- `left_click` - click at `[x, y]`
- `type` - type text string
- `key` - press key combo (e.g., `ctrl+s`)
- `mouse_move` - move cursor

**Enhanced (20250124+):**
- `scroll` - scroll with direction and amount
- `left_click_drag` - drag between coordinates
- `right_click`, `middle_click`, `double_click`, `triple_click`
- `hold_key` - hold key for duration
- `wait` - pause between actions

**Latest (20251124):**
- `zoom` - inspect screen region at full resolution

## Safety

Computer use carries risks. Follow these guidelines:

1. **Use a sandbox**: Run in Docker or a VM, not your main OS
2. **Limit access**: Do not provide login credentials unless
   necessary, and never for banking or sensitive services
3. **Set iteration caps**: Always use `max_iterations` to
   prevent runaway API costs
4. **Human approval**: For actions with real-world consequences,
   pass `confirm_callback` (`--confirm` on the CLI). It returns
   True to run the action and False to reject it. `on_action` only
   observes actions, and its return value is ignored
5. **Close sensitive apps**: the model sees the full screen via
   screenshots; close anything private before starting

## Environment Requirements

**Linux (native or WSL2 with WSLg):**

```bash
sudo apt install xdotool scrot xclip
```

**Headless (Docker/CI):**

```bash
# Install Xvfb for virtual display
sudo apt install xvfb xdotool scrot xclip
Xvfb :1 -screen 0 1920x1080x24 &
export DISPLAY=:1
```

## Prompting Tips

1. Be specific about each step of the task
2. Add "After each step, take a screenshot and verify" to
   catch mistakes early
3. Use keyboard shortcuts when UI elements are hard to click
4. Provide example screenshots for repeatable workflows
5. Set a system prompt with domain-specific instructions

## Exit Criteria

- [ ] `uv run python -m phantom.cli --check` exits 0 before any
  task is launched; if it fails, required OS tools (xdotool,
  scrot, xclip) are installed or Xvfb is started before
  proceeding
- [ ] `max_iterations` set on every `run_loop()` call; no task
  launched without an explicit iteration cap to prevent runaway
  API costs
- [ ] Final result includes `result.iterations` count and
  `result.final_text` confirming the task outcome; empty
  `final_text` treated as failure, not success
- [ ] Sensitive applications (password managers, banking, private
  files) closed before task starts; task prompt does not contain
  raw credentials
