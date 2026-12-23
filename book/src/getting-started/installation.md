# Installation

This guide walks you through adding Night Market Flow to your Claude Code
setup, the most complete install path. For other agents, see
[opkg](#alternative-opkg-openpackage) and
[skill files only](#alternative-skill-files-only).

## Prerequisites

- **Claude Code** 2.1.16+ (2.1.32+ for agent teams features)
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
and review patterns that enhance Night Market plugins.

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

The marketplace was called `claude-night-market` before December 2026.
An install under that name keeps working and keeps getting updates, so
moving is optional. Claude Code cannot rename a marketplace, and adding
the repository again keeps the old name.

Do not uninstall the plugins to move them. An uninstall deletes the
plugin's saved data, such as memory-palace captures. The migration
script copies the data first, then moves each plugin:

```bash
curl -fsSLO https://raw.githubusercontent.com/athola/night-market-flow/master/plugins/leyline/scripts/migrate_marketplace.py
python3 migrate_marketplace.py          # Show the plan
python3 migrate_marketplace.py --apply  # Move the plugins
```

A version pin carries over. Restart Claude Code afterward. Then check
four things:

- **Auto-update** is off again for the new marketplace.
- **Options** do not move. The script names each plugin to configure
  again.
- **oracle** needs `/oracle:setup` again if you had set it up.
- **Project files** that name `<plugin>@claude-night-market`, such as
  `enabledPlugins` in a repository's `.claude/settings.json`, need the
  new name. A plugin installed for one project has to be moved from that
  project, and the script stops when it finds one.

The old data directories stay in `~/.claude/plugins/data/`. Delete them
when you have checked the new ones.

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
