---
name: install-watchdog
description: >-
  Install the egregore watchdog daemon for automatic
  session relaunching
usage: >-
  /egregore:install-watchdog [--window <duration>]
  [--interval SECONDS]
---

# install-watchdog

Install a system-level daemon that monitors the egregore
and relaunches it after crashes, rate limits, or context
overflows.

Invoke `Skill(egregore:install-watchdog-playbook)`, which carries the launchd
and systemd installation steps and the troubleshooting.

## Prerequisites

- `jq` must be installed (used to parse manifest and
  budget files).
- The agent CLI must be on your PATH: `claude` by default,
  or the first word of `agent.relaunch_command` in
  `.egregore/config.json`.

## Options

| Option       | Default | Description                   |
|--------------|---------|-------------------------------|
| `--window`   | `5h`    | Time window for the session   |
| `--interval` | `300`   | Check interval in seconds     |

## See Also

- `/egregore:uninstall-watchdog` to remove the daemon.
- `/egregore:summon` to start processing.
