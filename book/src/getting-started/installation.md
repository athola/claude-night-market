# Installation

This guide walks you through adding Night Market Flow to your Claude Code
setup, the most complete install path. For other agents, see
[Using Other Agents](other-agents.md).

## Prerequisites

- **Claude Code** 2.1.16+ (2.1.32+ for agent teams, 2.1.38+ for security
  features, 2.1.287+ for the context and loop bands that conserve and
  egregore draw above the prompt)
- **Python 3.9+**: required for hook execution.
  macOS ships Python 3.9.6 as the system interpreter;
  hooks run under this rather than virtual environments.
  Plugin packages may target higher versions (3.10+, 3.12+) via `uv`.

## Step 1: Add the Marketplace

Open Claude Code and run:

```bash
/plugin marketplace add athola/night-market-flow
```

This registers the marketplace, making all plugins available for installation.

<div class="achievement-unlock" data-achievement="marketplace-added">
Achievement Unlocked: Marketplace Pioneer
</div>

## Step 2: Browse Available Plugins

View the marketplace contents:

```bash
/plugin marketplace list
```

You'll see plugins organized by layer:

| Layer | Plugins | Purpose |
|-------|---------|---------|
| Meta | abstract | Plugin infrastructure |
| Foundation | imbue, sanctum, leyline | Core workflows |
| Utility | conserve, conjure | Resource optimization |
| Domain | archetypes, pensive, parseltongue, memory-palace, spec-kit, minister, attune | Specialized tasks |

## Step 3: Install Individual Plugins

Install plugins based on your needs:

```bash
# Git and workspace operations
/plugin install sanctum@night-market-flow

# Specification-driven development
/plugin install spec-kit@night-market-flow

# Code review toolkit
/plugin install pensive@night-market-flow

# Python development
/plugin install parseltongue@night-market-flow
```

## Step 4: Verify Installation

Check that plugins loaded correctly:

```bash
/plugin list
```

Installed plugins appear with their available skills and commands.

## Optional: Install Superpowers

For enhanced methodology integration:

```bash
/plugin install superpowers@claude-plugins-official
```

Superpowers provides TDD, debugging,
and review patterns that enhance Night Market Flow plugins.

## Alternative: opkg (OpenPackage)

Each plugin ships an `openpackage.yml` manifest for installation via opkg:

```bash
opkg i gh@athola/night-market-flow --plugins sanctum
opkg i gh@athola/night-market-flow --plugins pensive,spec-kit
```

Plugins that depend on shared runtime skills (attune, conjure, imbue,
memory-palace, parseltongue,
sanctum) automatically pull `packages/core` as a dependency.

## Alternative: One Shell Command

On Claude Code 2.1.275 or later, one command adds the marketplace and
installs a plugin:

```bash
claude plugin install sanctum --marketplace athola/night-market-flow
```

## Alternative: Skill Files Only

[`npx skills`](https://github.com/vercel-labs/skills) copies the skill
files alone into `.claude/skills/`. Commands, agents, and hooks are not
installed. Without hooks, the TDD gates and safety guards do not run.

## Updates

Auto-update is off for third-party marketplaces until you turn it on.
Open `/plugin`, go to **Marketplaces**, select `night-market-flow`,
and choose **Enable auto-update**. Without it, run
`claude plugin update <plugin>@night-market-flow` to pick up a
release.

## Moving from claude-night-market

The project was Claude Night Market until December 2026. The new name
says what it holds, captured workflows, for any AI coding agent and not
Claude Code alone.

| What | Old | New |
|------|-----|-----|
| Repository | `athola/claude-night-market` | `athola/night-market-flow` |
| Marketplace | `claude-night-market` | `night-market-flow` |
| Install id | `<plugin>@claude-night-market` | `<plugin>@night-market-flow` |
| Book | `athola.github.io/claude-night-market` | `athola.github.io/night-market-flow` |

GitHub redirects the old repository address. The old book address does
not redirect, so update bookmarks. To update a clone:

```bash
git remote set-url origin https://github.com/athola/night-market-flow.git
```

These names did not change: every plugin, skill and command, the
`night-market` package on ClawHub, and leyline's
`CLAUDE_NIGHT_MARKET_NO_STAR_PROMPT` setting.

An install under the old name moves to the new one by itself when it
includes leyline, which 14 of the other plugins bring in:

1. The first session after your plugins update tells you about the move.
2. A session at least a day later moves the plugins in the background.
3. The session after that reports the result.

Your plugins keep working throughout, and so do sessions that are
already open. Each plugin keeps its saved data, its options and its
enabled or disabled state. A version pin carries over, but a pin from
before the rename holds you on the old name.

**To move now**, run `/leyline:migrate-marketplace`. It shows the plan
and asks first. A fork or a mirror stays on its own address. Without
leyline, run the script yourself:

```bash
curl -fsSLO https://raw.githubusercontent.com/athola/night-market-flow/master/plugins/leyline/scripts/migrate_marketplace.py
python3 migrate_marketplace.py          # Show the plan
python3 migrate_marketplace.py --apply  # Move the plugins
```

**To stay on the old name**, set `NIGHT_MARKET_FLOW_NO_MIGRATE=1` in your
environment. The old name keeps working and keeps getting updates.

Do not uninstall the plugins or remove the marketplace to move by hand.
Both delete saved data, such as memory-palace captures.

Three things need you:

- **Auto-update** is off again for the new marketplace. Turn it on as
  described in [Updates](#updates).
- **Project files** that name `<plugin>@claude-night-market`, such as
  `enabledPlugins` in a repository's `.claude/settings.json`, need the
  new name.
- **A plugin installed for one project** stops the move, and the script
  names it. From that project, uninstall it with
  `claude plugin uninstall --keep-data --scope project`, then run the move
  and install it again under the new name.

The move does not run in CI, in print mode (`claude -p`) or in SDK
sessions. If you only use those, run the script. In
`~/.claude/plugins/data/`, each old directory name becomes a link to the
new one, which you can delete later. The script keeps its log, and your
plugin settings from before the move, in
`~/.local/state/night-market-flow/`. The copy holds plugin names, options
and sources, and none of your other settings.

## Recommended Plugin Sets

### Minimal Setup
For basic git workflows:
```bash
/plugin install sanctum@night-market-flow
```

### Development Setup
For active feature development:
```bash
/plugin install sanctum@night-market-flow
/plugin install imbue@night-market-flow
/plugin install spec-kit@night-market-flow
```

### Full Setup
For detailed workflow coverage:
```bash
/plugin install abstract@night-market-flow
/plugin install imbue@night-market-flow
/plugin install sanctum@night-market-flow
/plugin install leyline@night-market-flow
/plugin install conserve@night-market-flow
/plugin install pensive@night-market-flow
/plugin install spec-kit@night-market-flow
```

## Post-Installation Setup

Several plugins register Setup hooks that run one-time initialization
(directory creation, index building, configuration).
Trigger them after installing:

```bash
# One-time initialization: runs Setup and SessionStart hooks, then exits
claude --init-only

# Periodic maintenance (weekly or monthly). Print mode only, so it
# needs a prompt and runs one query.
claude -p --maintenance "Report what maintenance ran."
```

`--init-only` runs setup tasks like creating knowledge garden
directories (memory-palace) and initializing caches (conserve).
`--maintenance` handles heavier operations like rebuilding indexes,
cleaning stale captures, and rotating logs. Plain `claude --init` does
nothing in an interactive session: the
[CLI reference](https://code.claude.com/docs/en/cli-reference) limits
`--init` and `--maintenance` to `-p` mode.
Neither runs automatically on every session.

## Troubleshooting

### Plugin not loading?

1. Verify marketplace was added: `/plugin marketplace list`
2. Check for typos in plugin name
3. Restart Claude Code session

### Conflicts between plugins?

Plugins are composable. If you experience issues:
1. Check the plugin's README for dependency requirements
2. Validate foundation plugins (imbue,
   leyline) are installed if using domain plugins

## Next Steps

Continue to [Your First Plugin](first-plugin.md) for a hands-on tutorial.
