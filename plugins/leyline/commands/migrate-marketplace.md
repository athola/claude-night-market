---
name: migrate-marketplace
description: Move installed plugins from claude-night-market to night-market-flow with their saved data and options.
usage: /migrate-marketplace [--apply]
disable-model-invocation: true
---

# Migrate Marketplace

This command is a Claude Code extra: it drives Claude Code's plugin
manager and has no meaning under other agents.

The marketplace `claude-night-market` is now `night-market-flow`. Claude
Code does not move an install to a new marketplace name. This command
does, now, instead of waiting for the session hook to do it.

## Modes

| Flag | Behavior |
|------|----------|
| (default) | Show the plan, ask, then move the plugins |
| `--apply` | Move the plugins without asking |

## Execution

1. Print the plan. This changes nothing.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/migrate_marketplace.py"
   ```

2. If the output says `Nothing to migrate`, continue with step 5. It
   removes what an interrupted move left behind.
3. If the command exits with 1, report its message and stop. It names
   what blocks the move, and nothing was changed.
4. Show the plan to the user. Ask for confirmation unless the arguments
   contain `--apply`.
5. Move the plugins. Allow 10 minutes.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/migrate_marketplace.py" --apply
   ```

6. Report the result and every note that the script prints. Tell the user
   to restart Claude Code.

If the move stops partway, run the same command again. It continues from
the current state, and the plugins keep working until it is done.

Do not uninstall a plugin or remove the marketplace by hand to finish the
move. Both delete saved data.

## What moves

- Every plugin, its options, and its enabled or disabled state
- Its saved data. The old directory name stays as a link to the new one.
- The marketplace source, with a pinned ref or a sparse checkout. A fork
  or a mirror stays on its own address.

Auto-update does not move. Turn it on again in `/plugin`, under
**Marketplaces**.

A plugin that is installed for one project stops the move. Move it by
hand from that project first.

## See Also

- `/leyline:update-all-plugins` - Update every installed plugin
- `/leyline:reinstall-all-plugins` - Reinstall to repair the cache
