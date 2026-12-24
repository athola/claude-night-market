---
name: control-desktop
description: Run a computer use task on the desktop via a vision and action API
args: task description
---

# /control-desktop

Run a computer use task with a vision model: Anthropic's computer-use
API by default, or any OpenAI-compatible endpoint.

## Usage

```
/control-desktop <task description>
```

## What it does

1. Checks that display tools are available (xdotool, scrot)
2. Verifies that the API key is set, for Anthropic and OpenAI. Other
   endpoints may take none, so a missing key is not reported there
3. Runs the phantom agent loop with the given task
4. Reports results including iterations and actions taken

## Example

```
/control-desktop Open the file manager and create a new folder called "reports"
```

## Prerequisites

- For Anthropic: `ANTHROPIC_API_KEY` set
- For another model: `--provider openai-compatible --base-url <url>
  --model <name>`, with `PHANTOM_API_KEY` if the endpoint needs a key.
  `OPENAI_API_KEY` also works, for `https://api.openai.com` only
- Display tools installed: `sudo apt install xdotool scrot xclip`
- An active X11 display (native Linux, WSLg, or Xvfb)

## Implementation

```bash
cd plugins/phantom && uv run python -m phantom.cli "$ARGS"
```
