# Night Market Flow

[![Version](https://img.shields.io/badge/version-2.0.0-blue)](CHANGELOG.md)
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

*New to Claude Code? Start with its
[official docs](https://code.claude.com/docs/en/overview). For the design
rationale behind a plugin, see [the book](book/src/plugins/README.md).*

<p align="center">
  <img src="assets/gifs/skills-showcase.gif" alt="Night Market Flow skills in action" width="720">
</p>

## Install

In Claude Code:

```bash
/plugin marketplace add athola/night-market-flow
/plugin install sanctum@night-market-flow
```

Then run `claude --init-only` once in a terminal, for the plugins' setup.
You need **Claude Code 2.1.16+** and **Python 3.9+**, which macOS ships.
The [Installation Guide][install] covers other install methods, updates,
and the few features that need a newer version.

**In another agent** (Codex, Cursor, Gemini CLI and others), clone the
repository and point the agent at `plugins/<plugin>/skills/`. Hooks and
slash commands are Claude Code extras. [Using other agents][other-agents]
has the OpenPackage and OpenClaw installs, and the parts that run without
Claude Code.

> ⚠️ Plugins run inside your agent session. They can read and edit your
> repo, run shell commands and call external services. **Review any plugin
> before you install it.** Three features contact other services by default:
> `imbue` looks up unfamiliar package names before an install, `conjure`
> sends delegated prompts to the model CLIs you have set up, and `leyline`
> moves an install made under the old name.
> [Safety, network and data][safety] lists each one and how to turn it off.

## A feature, start to finish

These steps use `attune`, `imbue`, `pensive` and `sanctum`. Install each
one as above.

1. `/attune:mission` takes an idea through a brief, a spec, a plan and the
   code.
2. `imbue` stops implementation code that has no failing test yet.
3. `/full-review` reviews the change. `/refine-code` cleans it up.
4. `/prepare-pr` runs the checks and drafts the pull request.
5. `/fix-pr` answers review comments, and `/catchup` rebuilds your context
   after a break.

In another agent, have it follow the command's file, such as
`plugins/sanctum/commands/prepare-pr.md`. The
[Common Workflows Guide][workflows] walks through each step.

## What's Inside

23 plugins in four layers. Install any of them alone. What one depends on
comes with it.

| Layer | Plugin | What it does | Start with |
|-------|--------|--------------|------------|
| **Foundation** | [`sanctum`](book/src/plugins/sanctum.md) | Git work: commits, pull requests, docs and version bumps | `/prepare-pr` |
|  | [`imbue`](book/src/plugins/imbue.md) | Test-first enforcement, evidence for claims, scope checks | `/catchup` |
|  | [`leyline`](book/src/plugins/leyline.md) | Shared runtime for the others: auth, quotas, error handling | installed as a dependency |
| **Utility** | [`conserve`](book/src/plugins/conserve.md) | Context and token use, dead-code cleanup, command guards | `/unbloat` |
|  | [`conjure`](book/src/plugins/conjure.md) | Hands work to seven external model CLIs or a local model | `Skill(conjure:provider-setup)` |
|  | [`hookify`](book/src/plugins/hookify.md) | Your own rules for what an agent may do | `/hookify` |
|  | [`egregore`](book/src/plugins/egregore.md) | Runs work items unattended, and restarts after a crash | `/egregore:summon` |
|  | [`herald`](book/src/plugins/herald.md) | GitHub, Slack and Discord notifications | [setup](plugins/herald/README.md) |
|  | [`oracle`](book/src/plugins/oracle.md) | Local ML inference, off until you set it up | `/oracle-setup` |
| **Domain** | [`attune`](book/src/plugins/attune.md) | A project from idea to working code | `/attune:mission` |
|  | [`spec-kit`](book/src/plugins/spec-kit.md) | Specification, then plan, then tasks, then code | `/speckit-specify` |
|  | [`pensive`](book/src/plugins/pensive.md) | Code, architecture and security review | `/full-review` |
|  | [`parseltongue`](book/src/plugins/parseltongue.md) | Python tests, async, performance and packaging | `/analyze-tests` |
|  | [`minister`](book/src/plugins/minister.md) | GitHub issues and delivery metrics | `/create-issue` |
|  | [`scribe`](book/src/plugins/scribe.md) | Writes and cleans up docs, and finds AI-sounding prose | `/doc-polish` |
|  | [`tome`](book/src/plugins/tome.md) | Research across code, forums, papers and the web | `/tome:research-session` |
|  | [`memory-palace`](book/src/plugins/memory-palace.md) | Stores and finds what you learned | `/palace` |
|  | [`gauntlet`](book/src/plugins/gauntlet.md) | Quizzes you on a codebase until you know it | `/gauntlet` |
|  | [`cartograph`](book/src/plugins/cartograph.md) | Diagrams of a codebase | `/visualize` |
|  | [`archetypes`](book/src/plugins/archetypes.md) | Helps you choose an architecture | `Skill(archetypes:architecture-paradigms)` |
|  | [`scry`](book/src/plugins/scry.md) | Terminal and browser recordings | `/record-terminal` |
|  | [`phantom`](book/src/plugins/phantom.md) | Controls a desktop with any vision model | `/control-desktop` |
| **Meta** | [`abstract`](book/src/plugins/abstract.md) | Write, test and improve skills and hooks | `/create-skill` |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.svg">
  <img alt="Plugin architecture across Foundation, Utility, Domain, and Meta layers" src="assets/architecture-light.svg">
</picture>

Every skill, command and agent is in the
[Capabilities Reference](book/src/reference/capabilities-reference.md).

## Documentation

- [Quick Start](book/src/getting-started/quick-start.md) and
  [Tutorials](book/src/tutorials/README.md): learn by doing
- [Common Workflows][workflows]: which command for which task
- [Safety, network and data][safety]: guards, and what leaves your machine
- [Plugin Development Guide][dev-guide]: write or change a plugin
- [Architecture Decision Records](docs/adr/): why things are as they are
- [CHANGELOG](CHANGELOG.md)

## Contributing

`make test` runs every suite, `make lint` checks, and `make fix` formats.
Start with the [Plugin Development Guide][dev-guide].
[CONSTITUTION.md](CONSTITUTION.md) holds the rules that override any skill
or hook, and [STEWARDSHIP.md](STEWARDSHIP.md) is the maintenance contract.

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
[other-agents]: book/src/getting-started/other-agents.md
[safety]: book/src/reference/safety-and-network.md
