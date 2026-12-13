# Claude Code marketplace plugin checklist

Draft for the claude-night-market wiki or a gist (rundown 2026-11-14,
action 2). Lines cite the Claude Code docs. The two marked *validator*
come from running `claude plugin validate --strict` on
claude-night-market itself. At v2.1.346 (2026-12-13) it passes with one
kind of warning: 19 of 23 plugin READMEs lack the install line. The
marketplace manifest already keeps plugin-level fields off its top level.
Review before linking it from the README.

## Plugin

- [ ] `.claude-plugin/plugin.json` exists, or the plugin relies on the
      default layout (the manifest is optional). If present, `name` is
      the only required field
      ([manifest reference](https://code.claude.com/docs/en/plugins/manifest-reference)).
- [ ] `name` is kebab-case, has no spaces, `@`, `:` or path separators,
      and does not start with a reserved prefix such as `claude-` or
      `anthropic-`.
- [ ] Components sit at the plugin root: `skills/<name>/SKILL.md`,
      `commands/*.md`, `agents/*.md`, `hooks/hooks.json`, `.mcp.json`.
      Only `plugin.json` lives in `.claude-plugin/`.
- [ ] Manifest paths start with `./` and never escape the plugin root
      with `../`.
- [ ] Scripts reference `${CLAUDE_PLUGIN_ROOT}` and keep state in
      `${CLAUDE_PLUGIN_DATA}`, because the root changes on every update.
- [ ] `version` is bumped on every release. A pinned version keeps users
      on the cached copy until the string changes
      ([troubleshooting](https://code.claude.com/docs/en/plugins/troubleshooting)).
- [ ] `description`, `author.name`, `repository`, `license` (SPDX) and
      `keywords` are filled in **in `plugin.json`**, so the plugin is
      discoverable.
- [ ] The plugin README has a one-step install line, e.g.
      `/plugin install <name> --marketplace <owner>/<repo>` (*validator*:
      19 of 23 claude-night-market plugins lack it).

## Marketplace entry

- [ ] `.claude-plugin/marketplace.json` has `name`, `owner.name` and
      `plugins` ([marketplace reference](https://code.claude.com/docs/en/plugins/marketplace-reference)).
- [ ] Each entry has `name` and `source`. The entry `name` matches the
      plugin's manifest `name`; otherwise installs fail with
      `Plugin "<name>" not found in marketplace`.
- [ ] `marketplace.json` has no plugin-level fields at its top level:
      `homepage`, `repository`, `license` and `keywords` there are
      unknown and ignored (*validator*: claude-night-market passes).
- [ ] Relative sources start with `./`, contain no `..`, and point at a
      directory that exists. `validate` passes a missing directory, but
      install then fails.

## Before you submit

- [ ] `claude plugin validate <dir> --strict` exits 0.
- [ ] A fresh install works: `/plugin marketplace add <repo>`, install,
      then `/plugin` → **Errors** is empty.
