# egregore

Autonomous agent orchestrator for full development
lifecycles with session budget management and crash
recovery.

## Overview

Egregore spawns autonomous agent sessions that execute
multi-step development tasks without human input. It
manages session budgets, provides crash recovery via a
watchdog daemon, and validates output quality before
merging. Claude Code is the default agent; the `agent`
section of `.egregore/config.json` names another CLI for
the watchdog's relaunch and for the night run's judge. The
hooks that keep a session looping are Claude Code extras.

## Installation

```bash
/plugin install egregore@claude-night-market
```

## Skills

| Skill | Description | When to Use |
|-------|-------------|-------------|
| `summon-playbook` | Spawn autonomous session with budget | Delegating full tasks |
| `quality-gate` | Pre-merge quality validation | Before merging autonomous work |
| `install-watchdog-playbook` | Install crash-recovery watchdog | Setting up monitoring |
| `uninstall-watchdog-playbook` | Remove watchdog | Cleaning up monitoring |

## Commands

| Command | Description |
|---------|-------------|
| `/summon` | Spawn autonomous agent session |
| `/dismiss` | Terminate autonomous session |
| `/status` | Check session status |
| `/install-watchdog` | Install crash-recovery daemon |
| `/uninstall-watchdog` | Remove watchdog daemon |

## Agents

| Agent | Description |
|-------|-------------|
| `orchestrator` | Manages autonomous development lifecycle |
| `sentinel` | Watchdog agent for crash recovery |

## Usage Examples

### Spawn an Autonomous Session

```bash
# Summon with default budget
/summon "Implement feature X"

# Check status
/status

# Dismiss when done
/dismiss
```

### Install Watchdog

```bash
# Set up crash recovery monitoring
/install-watchdog

# Remove when no longer needed
/uninstall-watchdog
```

## Hooks

| Hook | Event | Description |
|------|-------|-------------|
| `session_start_hook.py` | SessionStart | Injects manifest context into new sessions |
| `user_prompt_hook.py` | UserPromptSubmit | Reminds orchestrator to resume after user interrupts |
| `stop_hook.py` | Stop | Prevents early exit while work items remain |

The `UserPromptSubmit` hook lets users interact with a
running egregore session without breaking the orchestration
loop. After handling the user's request, the orchestrator
re-reads the manifest and resumes where it left off.

## Self-Healing Heartbeat

A recurring cron (`*/5 * * * *`) detects stalled pipelines
and re-enters the orchestration loop automatically.
This catches edge cases where context compaction or
unexpected errors break the loop despite the hooks.

## Stop Hook Stall Bound

The Stop hook blocks the session from stopping while the
manifest holds active work, which is how the loop continues
without a human turn. Because that condition is static,
blocking on it alone re-injects the prompt forever. Dogfooding
measured ten turns and roughly $0.70 of Opus for a one-word
prompt in a project whose manifest had active items and no
way to advance them.

The block is bounded by stall detection. The hook hashes
`manifest.json` and keeps a count in
`.egregore/stop-hook-state.json`:

| Event | Effect |
|---|---|
| Manifest hash changed since the last block | Count resets to zero |
| New `session_id` (a watchdog relaunch) | Count resets to zero |
| Block with the hash unchanged | Count increments |
| Count reaches `EGREGORE_STOP_MAX_STALLS` (default 3) | Hook approves the stop and stays released until the hash changes |
| State file cannot be written | Hook approves the stop |

The last row is deliberate. An unbounded block is the
failure being bounded here, and a released stop is
recoverable because the watchdog relaunches the session. A
step that legitimately runs longer than three turns without
writing the manifest is paused rather than lost, since the
watchdog relaunches it on the next tick with a fresh count.
Raise `EGREGORE_STOP_MAX_STALLS` to give such steps more
room.

**What the bound does not settle.** Stop-hook re-injection
is not an upstream-documented continuation mechanism. The
sanctioned primitives, `/loop` and `CronCreate`, are
session-scoped and cannot replace it. This bound prices
the ride and does not sanction it. The full record,
including the alternatives considered and what would retire
the reliance, is
[ADR-0022](../../../docs/adr/0022-stop-hook-reinjection-as-continuation.md).
The bound takes manifest bytes as its definition of
progress. A session that writes the manifest every turn
without advancing the pipeline still loops. That is not the
measured failure, where a stuck session wrote nothing at
all.

**Residual cost, unbounded by this change.** A watchdog tick
that finds a dead session relaunches into a fresh stall
budget. An item stuck without manifest writes therefore
costs about three turns per relaunch, every tick, for as
long as the timer runs. Bounding one relaunch does not bound
their product. That product is the systemd timer decision,
and the escape hatch stays the same:

```bash
systemctl --user disable --now egregore-watchdog.timer
```

## Architecture

Egregore uses a convention-based approach where
autonomous sessions follow project conventions stored
in `conventions/`. The orchestrator agent manages the
session lifecycle, while the sentinel agent monitors
for crashes and restarts sessions as needed.

## Manifest and Alerts

The orchestrator changes `.egregore/manifest.json` only through
`scripts/manifest.py` (`init`, `next`, `advance`, `fail`,
`decide`, `start-session`). Work items run one at a time, and
each walks the pipeline steps in order. The script writes back
the keys it does not model, and the run mode is one of them.

Alerts go through `scripts/notify.py --event <event>`, which
delegates to herald. It prints the alert and posts nothing
unless the environment sets `EGREGORE_ALERTS_SEND=1`.

## Cross-Item Learning

The `learning` module reads decision logs from completed
work items and extracts reusable patterns in four
categories: tech stack, failure mode, architecture and
approach. Each pattern records its frequency and its success
rate across items, and `build_learning_context()` turns the
high-frequency ones into a briefing. The orchestrator runs
`scripts/learning.py` before each item and prepends the
briefing to the item's context. Patterns persist in
`.egregore/learning/patterns.json`.

## Related Plugins

- [conjure](conjure.md): External LLM delegation
- [conserve](conserve.md): Context management
- [sanctum](sanctum.md): Git workflow integration
