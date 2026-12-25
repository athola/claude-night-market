# Night Market Flow

Night Market Flow captures software workflows for AI coding agents. It
contains 23 plugins that automate git operations, code review, and
specification-driven development. They install as a Claude Code plugin
marketplace, and the skills also work in any agent that reads
`SKILL.md` files.

> **Renamed in December 2026.** This project was Claude Night Market. If
> you installed it as `claude-night-market`, see
> [Moving from claude-night-market][move].

[move]: getting-started/installation.md#moving-from-claude-night-market

Each plugin operates independently,
allowing you to install only the components required for your specific workflow.

## Architecture

The ecosystem uses a layered architecture to manage dependencies
and token usage.

1.  **Domain Specialists**: Plugins like `pensive` (code review)
    and `minister` (issue tracking) provide high-level task automation.
2.  **Utility Layer**: Provides resource management services,
    such as token conservation in `conserve`.
3.  **Foundation Layer**: Implements core mechanics used across the ecosystem,
    including permission handling in `sanctum`.
4.  **Meta Layer**: `abstract` provides tools for cross-plugin validation
    and enforcement of project standards.

## Design Philosophy

The project prioritizes token efficiency through shallow dependency chains.
Progressive loading ensures that plugin logic enters the system prompt only
when a specific feature is active.
We enforce a "specification-first" workflow,
requiring a written design phase before code generation begins.

## Claude Code Integration

Plugins require Claude Code 2.1.0 or later to use features like:
- **Hot-reloading**: Skills update immediately upon file modification.
- **Context Forking**: Risky operations run in isolated context windows.
- **Lifecycle Hooks**: Frontmatter hooks execute logic at specific execution
  points.
- **Wildcard Permissions**:
  Pre-approved tool access reduces manual confirmation prompts.

## Integration with Superpowers

These plugins integrate with the [superpowers](https://github.com/obra/superpowers) marketplace. While Night Market Flow handles high-level process and workflow orchestration, superpowers provides the underlying methodology for TDD, debugging, and execution analysis.

## Quick Start

```bash
# 1. Add the marketplace
/plugin marketplace add athola/night-market-flow

# 2. Install a plugin
/plugin install sanctum@night-market-flow

# 3. Use a command
/prepare-pr

# 4. Invoke a skill
Skill(sanctum:git-workspace-review)
```
