# Using Other Agents

For someone who uses Codex, Cursor, Gemini CLI, OpenClaw or another agent
that reads `SKILL.md` files. The skills work there. Hooks, slash commands,
and the context and loop bands are Claude Code extras, so the TDD gates
and safety guards do not run elsewhere unless you wire them in.

## Install

```bash
# Codex, Cursor, Gemini CLI and others: point the agent at the skills
git clone https://github.com/athola/night-market-flow
#   then have it read plugins/<plugin>/skills/<skill>/SKILL.md

# OpenPackage
opkg i gh@athola/night-market-flow --plugins sanctum,pensive

# OpenClaw and NemoClaw, from ClawHub
openclaw skills install night-market
```

Where a guide says to run a slash command, ask your agent to follow the
skill of the same name. The same applies in Claude Code when the `Skill`
tool is unavailable: read the `SKILL.md` file directly.

## Parts that run without Claude Code

These have their own entry points and work with any agent or model:

- **hookify:** `plugins/hookify/scripts/hookify_check.py` checks a
  command, file edit or prompt against your rules and exits 2 on a
  block, so it fits any agent's pre-run hook or CI.
- **phantom:** `--provider openai-compatible --base-url ...` drives
  computer use with any vision model behind an OpenAI-style API,
  local servers included.
- **conjure:** any agent can host the War Room, and
  `WAR_ROOM_FALLBACK_CMD` names the CLI for its fallback seat.
- **egregore:** `agent.relaunch_command` and `agent.judge_command` in
  `.egregore/config.json` name the agent the watchdog restarts and the
  model that judges each task.
- **herald:** `DOUBLE_SHOT_LATTE_JUDGE_CMD` picks the CLI for the
  Stop-hook second opinion.
