# Leyline

Infrastructure and pipeline building blocks for AI coding agent plugins.

## Agent Support

The 19 skills teach their subject for any coding agent that reads
SKILL.md files (Claude Code, Codex, OpenClaw, Cursor and others), and
the Python helpers in `src/leyline` do not need Claude Code.

Two parts are Claude Code extras. The 7 hooks in `hooks/hooks.json` detect the
git platform, run a supply-chain check, optionally star the repository, fetch
recent GitHub Discussions, move an install to the marketplace's new name,
block edits that add inline lint suppressions such as `noqa`, and sanitize
fetched web content. The `/update-all-plugins`, `/reinstall-all-plugins` and
`/migrate-marketplace` commands drive Claude Code's plugin manager. Both load
only when you install through Claude Code. `plugin_data.py` and
`sibling_plugins.py` read Claude Code's plugin layout when it is there and
fall back to the plugin root in a source checkout.

## Quick Start

```bash
# Use quota management for rate-limited services
Skill(leyline:service-registry)  # quota-management module

# Implement standardized error handling
Skill(leyline:error-patterns)

# Set up authentication flows
Skill(leyline:authentication-patterns)
```

## Overview

Leyline provides shared utilities
and services to maintain consistent plugin functionality.
It handles resource tracking, service integration,
and pipeline patterns such as error handling and circuit breakers.
While Abstract manages evaluation and design,
Leyline delivers the technical components required for cross-plugin
communication and system stability.

## Skills

| Skill | Purpose | Use When |
|-------|---------|----------|
| `service-registry` | Manage external service connections, quotas, and usage logs. | Coordinating services, enforcing rate limits, or capturing audit trails and cost metrics. |
| `error-patterns` | Error classification at service boundaries. | Recovering from a failed API or delegated call. |
| `authentication-patterns` | Common auth flows. | Connecting to external APIs. |
| `content-sanitization` | Sanitize external content. | Loading Issues, PRs, or WebFetch results. |
| `damage-control` | Agent crash recovery. | Context overflow, merge conflicts, broken state. |
| `evaluation-framework` | Decision thresholds, scoring, and action utility. | Building evaluation criteria or gating agent dispatch. |
| `git-platform` | Cross-platform git forge commands. | Abstracting GitHub/GitLab/Bitbucket. |
| `ticket-writing` | Glanceable tickets in the project's own shape, else the why inline or one link away. | Creating or editing tracker tickets. |
| `markdown-formatting` | Line wrapping and style conventions. | Generating or editing markdown prose. |
| `progressive-loading` | Module-loading contract and its validators. | Wiring modules into a skill. |
| `risk-classification` | Inline 4-tier risk model. | Risk-based task routing. |
| `stewardship` | Stewardship principles and virtues. | Codebase improvement and health. |
| `testing-quality-standards` | Test quality guidelines and pytest configuration. | Ensuring high-quality tests or standardizing test setup. |

## Commands

| Command | Purpose |
|---------|---------|
| `/migrate-marketplace` | Move an install from `claude-night-market` to `night-market-flow`. |
| `/reinstall-all-plugins` | Refresh all Claude Code plugins (fixes cache issues). |
| `/update-all-plugins` | Update all installed Claude Code plugins. |
| `/verify-plugin` | Verify a plugin's behavioral contract history via GitHub SLSA attestations. |

## Workflow and Integration

Other plugins call Leyline for quota enforcement
and standardized error recovery.
The `quota_tracker` and `service_registry` utilities provide real-time
monitoring of service health and rate limit compliance.
These patterns use loose coupling to allow for progressive adoption throughout
the codebase. The reference, fallback and vendoring patterns a consuming
plugin chooses between are in `docs/cross-plugin-integration.md`.

## Optional Dependencies

| Package | Purpose | Fallback |
|---------|---------|----------|
| tiktoken | Accurate token estimation | Heuristic (~4 chars/token) |

For accurate token counts, install tiktoken:
```bash
pip install tiktoken
```

## Plugin Metadata Standards (Claude Code 2.0.73+)

This section applies to the Claude Code marketplace. Claude Code
2.0.73+ supports search filtering in the plugin discovery screen.
Descriptions should start with a direct statement of functionality,
such as "Infrastructure and pipeline building blocks for shared utilities."
Include searchable keywords like "quota management" or "error handling"
and mention specific capabilities like "circuit breakers"
or "auth flows." Descriptions should remain between 50
and 150 characters to ensure clarity in search results.

## Stewardship

Ways to leave this plugin better than you found it:

- An opportunity to document the quota tracker API so
  downstream plugins can integrate without reading source
- Error pattern examples could cover more recovery
  scenarios that other plugins encounter in practice
- The tiktoken fallback heuristic deserves a brief note
  explaining when it diverges from actual token counts
- Cross-plugin integration tests would help catch
  breakage early when Leyline interfaces change

See [STEWARDSHIP.md](../../STEWARDSHIP.md) for the full
stewardship principles guiding this project.
