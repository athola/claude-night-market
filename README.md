# Night Market Flow

[![Version](https://img.shields.io/badge/version-1.11.0-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Plugins](https://img.shields.io/badge/plugins-23-orange)](book/src/plugins/)
[![Skills](https://img.shields.io/badge/skills-202-teal)](book/src/reference/capabilities-reference.md)
[![Claude Code](https://img.shields.io/badge/Claude_Code-2.1.16%2B-purple)](https://code.claude.com/docs/en/overview)

**Captured workflows for AI coding agents.** Night Market Flow
packages how you plan, build, review, and ship software as skills,
hooks, and agents you install one plugin at a time. The skills are
plain `SKILL.md` files that any agent can read. Claude Code gets the
fullest install, as a plugin marketplace with hooks and slash
commands, and the same skills export to OpenClaw and ClawHub.

> **Renamed in December 2026.** This project was Claude Night Market, at
> `athola/claude-night-market`. It is now Night Market Flow, because the
> skills work with any coding agent. Existing Claude Code installs keep
> working. If yours includes leyline, as most do, it moves to the new name
> with its saved data a day after telling you.
> [What changed, and how to move now or stay][move].

The book is online at
[athola.github.io/night-market-flow](https://athola.github.io/night-market-flow).

*Written for a practitioner: someone who already uses an AI coding
agent and wants to know what these plugins do and whether to install
them. Claude Code is the most complete install path; if you are new to
it, start with the
[official docs](https://code.claude.com/docs/en/overview). For the
design rationale behind a plugin, see
[the book](book/src/plugins/).*

<p align="center">
  <img src="assets/gifs/skills-showcase.gif" alt="Night Market Flow skills in action" width="720">
</p>

## Install

### Claude Code

Requires **Claude Code 2.1.16+** (2.1.32+ for agent teams, 2.1.38+
for security features, 2.1.287+ for the context and loop bands that
conserve and egregore draw above the prompt) and **Python 3.9+** for
hooks, which is what macOS ships.

```bash
# Add the marketplace, then install the plugins you want
/plugin marketplace add athola/night-market-flow
/plugin install sanctum@night-market-flow      # Git workflows
/plugin install pensive@night-market-flow      # Code review
/plugin install spec-kit@night-market-flow     # Spec-driven dev
```

Run `claude --init-only` once after installing. It runs the plugins'
Setup hooks, then exits. Updates are not automatic for third-party
marketplaces. The [Installation Guide][install] shows how to enable
auto-update, and covers the one-command, `opkg`, and skill-files-only
install paths.

> If the `Skill` tool is unavailable, read skill files directly
> at `plugins/{plugin}/skills/{skill-name}/SKILL.md`.

### Other Agents

Any agent that reads `SKILL.md` files can use the skills. Pick the
route that fits your tool:

```bash
# Codex, Cursor, Gemini CLI and others: point the agent at the skills
git clone https://github.com/athola/night-market-flow
#   then have it read plugins/<plugin>/skills/<skill>/SKILL.md

# OpenPackage
opkg i gh@athola/night-market-flow --plugins sanctum,pensive

# OpenClaw and NemoClaw, from ClawHub
openclaw skills install night-market
```

Hooks, slash commands, and the context and loop bands are Claude
Code extras, so the TDD gates and safety guards below do not run
elsewhere. A few plugins have their own entry points that work with
any agent or model:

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

## Everyday Use

Night Market Flow is built around the loop you already work in.
A typical feature runs end to end on a handful of commands. In
Claude Code they are slash commands; in another agent, ask it to
follow the skill of the same name.

1. **Start a feature.** `/attune:mission` routes you through
   brainstorm, specify, plan, and execute phases.
2. **Write the code.** `imbue` enforces a failing test before
   the implementation is written.
3. **Review before you push.** `/full-review` runs a
   multi-discipline pass. `/refine-code` cleans up duplication
   and dead code.
4. **Ship it.** `/prepare-pr` runs quality gates and drafts a
   description that says who the change is for, where it lands
   inside and outside the codebase, and when it is fully
   integrated.
5. **Pick up where you left off.** `/catchup` rebuilds context
   from recent git history after a break.

The commands you reach for most:

| Task | Command |
|------|---------|
| Run the project lifecycle | `/attune:mission` |
| Initialize a new project | `/attune:arch-init` |
| Review a PR | `/full-review` |
| Address review feedback | `/fix-pr` |
| Implement an issue | `/do-issue` |
| Prepare a pull request | `/prepare-pr` |
| Write a spec | `/speckit-specify` |
| Catch up on changes | `/catchup` |
| Package project knowledge as skills | `/attune:skill-library-session` |
| Clean up the codebase | `/unbloat` |
| Pressure-test a decision | `/attune:war-room` |

Full task-by-task walkthroughs are in the
[Common Workflows Guide][workflows].

## What's Inside

23 plugins in four layers. Each installs independently, and
dependencies pull their shared runtime automatically.

**Foundation** is the base every other layer builds on:
`leyline` (auth, quotas, error patterns, trust verification),
`sanctum` (git, commits, PR prep, sessions), and `imbue`
(TDD enforcement, proof-of-work, scope guarding).

**Utility** handles cross-cutting concerns: `conserve` (context
and token optimization), `conjure` (hands work from any host agent
to seven external model CLIs plus a local runner), `hookify` (a
behavioral rules engine with a security catalog, usable outside
Claude Code), `egregore` (autonomous orchestration that can restart
any agent CLI), `herald` (notifications), and `oracle` (local ML
inference).

**Domain** is where the day-to-day work happens: `pensive` (code
and architecture review), `attune` (project lifecycle), `spec-kit`
(spec-driven development), `parseltongue` (Python), `minister`
(GitHub issues and DORA metrics), `memory-palace` (knowledge
organization), `archetypes` (architecture paradigms), `gauntlet`
(codebase learning), `phantom` (computer use with any vision
model), `scribe`
(documentation and slop detection), `scry` (recordings), `tome`
(research), and `cartograph` (codebase visualization).

**Meta** improves the system itself: `abstract` (skill authoring,
hook development, evaluation, and skill-stability tracking).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.svg">
  <img alt="Plugin architecture across Foundation, Utility, Domain, and Meta layers" src="assets/architecture-light.svg">
</picture>

The full skill, command, and agent inventory is in the
[Capabilities Reference](book/src/reference/capabilities-reference.md).

## Safety

> ⚠️ Plugins run inside your agent session and can read or
> edit your repo, run shell commands, and call external services.
> **Review any plugin before installing it.**

Five guards reduce the blast radius, but none replace your own
review. They run as Claude Code hooks; in another agent, wire
`hookify_check.py` into its pre-run hook to get the rule checks.

- **TDD gates** (`imbue`) block implementation writes that lack a
  failing test.
- **Destructive-command blockers** (`conserve`, `hookify`)
  auto-approve safe commands and halt or warn on `rm -rf`,
  `git push --force`, and production-shaped targets.
- **Credential-read denial** (`conserve`) refuses `cat`, `head`,
  `grep`, `rg` and `git show` on `.env`, `.netrc`, credential files
  and SSH keys.
- **External-content sanitizing** (`leyline`) strips invisible
  characters from web fetches and other external-tool output, and
  blocks prompt-injection phrases before the model reads them.
- **Additive-bias audits** (`leyline`) flag unjustified additions
  before commit.

[CONSTITUTION.md](CONSTITUTION.md) holds the rules that override any
conflicting skill or hook, each paired with what checks it.
[STEWARDSHIP.md](STEWARDSHIP.md) is the maintenance contract.

## Network and data

Five parts of the project reach off your machine. The two leyline
hooks are off until you turn them on in leyline's plugin options, which
Claude Code shows when you enable the plugin and lists in `/config`
(`claude plugin configure leyline` from a shell). Both use your existing
GitHub credentials and do nothing when `gh` is unauthenticated or the
network is unavailable.

- **Star the repo** (`leyline`, option `star_repo`, off by default). If
  these plugins help you, a star is welcome. With the option on, the
  next session stars this repository once, through `gh` or a
  `GITHUB_TOKEN` / `GH_TOKEN` variable, and says so. It never stars
  again, and an unstar stays. `CLAUDE_NIGHT_MARKET_NO_STAR_PROMPT=1`
  overrides the option.
- **Recent discussions** (`leyline`, option `discussions_context`, off by
  default). With the option on, each session start adds the current
  repository's recent Decisions and Insights discussions to the context,
  passed through the same sanitizer as fetched web content. On a public
  repository anyone can write a discussion.
- **Learnings posting** (`abstract`, `hooks/post_learnings_stop.py`,
  off by default). With `ABSTRACT_GITHUB_POSTING=1` set, on session stop,
  when `~/.claude/skills/LEARNINGS.md` has content, it posts a
  skill-usage discussion through `gh`, may promote high-severity items
  to issues, and posts insight-lens findings. The same variable lets
  `scripts/post_review_insights.py` post review findings, which it
  otherwise only prints. The target is `target_repo` in
  `~/.claude/skills/discussions/config.json`, else the current repo.
  With the variable set, `auto_post_learnings: false` in that file
  still turns off the learnings post.
- **Package lookups** (`imbue`, `hooks/guard_package_hallucination.py`).
  Before a `pip`, `uv`, `npm`, `pnpm`, `yarn`, `cargo`, `poetry` or
  `pdm` install runs, each package name that is not a known popular
  package is looked up on PyPI, npm or crates.io to confirm it exists.
  Only the name is sent. It is on by default.
  `IMBUE_PKG_REGISTRY_CHECK=0` disables the lookups, and a failed lookup
  never blocks the install.
- **Delegation** (`conjure`, also reached by `attune` missions and
  `egregore` steps) sends the prompt and the file contents it carries to
  the first external model CLI that answers, in the order Gemini, Qwen,
  MiniMax, GLM, Muse, Codex, OpenCode, under the credentials you
  configured for it. It runs by default. `CONJURE_DELEGATION=off`
  declines it for one run, and `"enabled": false` in
  `~/.claude/hooks/delegation/config.json` declines it on one machine.
  When no provider answers, the work stays on your machine.

## Plugin Development

```bash
make validate-all
make lint && make test   # checks only; rewrites nothing
make fix                 # ruff format + ruff check --fix
```

Skills use the open `SKILL.md` format so they work beyond Claude
Code; keep tool names in a skill as examples, not the only way.
A plugin directory holds `.claude-plugin/plugin.json` (metadata)
plus any of `commands/`, `skills/`, `hooks/`, `agents/`,
`workflows/`, and `tests/`, with a `Makefile` and
`pyproject.toml`. A `workflows/` script orchestrates several
subagents at once and runs only when you ask for one. Copy the
layout from an existing plugin such as `plugins/abstract`, then
see the [Plugin Development Guide][dev-guide] for structure and
naming conventions. Working on this repo needs **Python 3.12+**
and **GNU make 3.82+**. The guide covers both, including why
Xcode's make 3.81 reports a green build it did not run.

## Documentation

- [The book online](https://athola.github.io/night-market-flow)
- [Installation Guide](book/src/getting-started/installation.md)
- [Quick Start](book/src/getting-started/quick-start.md)
- [Common Workflows][workflows]
- [Plugin Development Guide][dev-guide]
- [Capabilities Reference](book/src/reference/capabilities-reference.md)
- [Tutorials](book/src/tutorials/README.md)
- [Architecture Decision Records](docs/adr/)
- [CHANGELOG](CHANGELOG.md)

Per-plugin pages are in `book/src/plugins/`.

## Stewardship and Contributing

Every plugin is entrusted to the community: steward rather than
own, and think several iterations ahead. Each plugin maintains
its own tests and docs. Run `make test` at the repo root to
execute every suite, and `/stewardship-health` to view per-plugin
health. Contribution guidelines are in the
[Plugin Development Guide][dev-guide].

## Acknowledgements

Night Market Flow started as a plugin marketplace for
[Anthropic Claude Code][claude-code], which remains its most complete
install path. Its skills also ship to [OpenClaw][openclaw] through
ClawHub. It integrates with [github/spec-kit][spec-kit-upstream]
(v1.4.0) and [obra/superpowers][superpowers-upstream] (v7.0.2, see
the [integration guide][superpowers-doc]). Its AI involvement is declared
under the [Quillx][quillx] disclosure standard as 3/5 (Adapted):
human-directed, AI-generated, and meaningfully edited.

## License

[MIT](LICENSE)

[claude-code]: https://docs.anthropic.com/en/docs/build-with-claude/claude-code
[dev-guide]: docs/plugin-development-guide.md
[workflows]: book/src/getting-started/common-workflows.md
[spec-kit-upstream]: https://github.com/github/spec-kit
[superpowers-upstream]: https://github.com/obra/superpowers
[superpowers-doc]: book/src/reference/superpowers-integration.md
[quillx]: https://github.com/QAInsights/Quillx
[install]: book/src/getting-started/installation.md
[move]: book/src/getting-started/installation.md#moving-from-claude-night-market
[openclaw]: bridge/openclaw/README.md
