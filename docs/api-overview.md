# API Overview

*Updated: 2026-09-28*

## API Surface Summary

Claude Night Market exposes 23 plugins through CLI
commands, Python packages, and skill-based APIs. The
inventory below is the canonical surface. Per-plugin
details follow in the next section.

## API Inventory

The ecosystem includes 136 CLI commands, 202 modular
skills, 58 specialized agents, and 13 Python packages
with public APIs. We also maintain 58 executable hooks.

| Plugin | Version | Commands | Skills | Agents | Python Package | CLI Entry |
|--------|---------|----------|--------|--------|----------------|-----------|
| abstract | 1.11.0 | 18 | 16 | 7 | Yes | abstract-skills |
| archetypes | 1.11.0 | 0 | 15 | 0 | No | - |
| attune | 1.11.0 | 11 | 14 | 2 | No | - |
| cartograph | 1.11.0 | 1 | 7 | 1 | No | - |
| conjure | 1.11.0 | 0 | 11 | 0 | No | quota-tracker, usage-logger, delegator |
| conserve | 1.11.0 | 6 | 12 | 5 | No | - |
| egregore | 1.11.0 | 5 | 4 | 2 | No | - |
| gauntlet | 1.11.0 | 6 | 7 | 1 | Yes | - |
| herald | 1.11.0 | 0 | 0 | 0 | No | - |
| hookify | 1.11.0 | 6 | 2 | 0 | No | - |
| imbue | 1.11.0 | 5 | 16 | 1 | No | - |
| leyline | 1.11.0 | 3 | 19 | 0 | Yes | - |
| memory-palace | 1.11.0 | 5 | 10 | 4 | Yes | - |
| minister | 1.11.0 | 3 | 3 | 0 | Yes | - |
| oracle | 1.11.0 | 1 | 1 | 0 | Yes | - |
| parseltongue | 1.11.0 | 3 | 4 | 4 | Yes | parseltongue |
| pensive | 1.11.0 | 15 | 14 | 6 | Yes | - |
| phantom | 1.11.0 | 1 | 1 | 1 | Yes | - |
| sanctum | 1.11.0 | 21 | 18 | 9 | Yes | - |
| scribe | 1.11.0 | 9 | 11 | 5 | Yes | - |
| scry | 1.11.0 | 2 | 4 | 1 | No | - |
| spec-kit | 1.11.0 | 11 | 3 | 3 | Yes | - |
| tome | 1.11.0 | 4 | 10 | 6 | Yes | - |

## Plugin Details

### Abstract (v1.11.0)
Validation and analysis framework for the ecosystem.
Includes commands for creating and validating skills, hooks,
and plugins (`validate-plugin`, `create-skill`).
Skills focus on governance, authoring, and evaluation, including
`skills-eval-playbook`, `rules-eval-playbook`, `modular-skills`, and
`hook-scope-guide`.
A daily learning aggregation hook generates LEARNINGS.md
and promotes findings to GitHub Issues or Discussions based on severity.

### Archetypes (v1.11.0)
Reference library for architecture paradigms.
Contains 15 skills covering patterns like hexagonal architecture,
microservices, and event-driven design.

### Attune (v1.11.0)
Project initialization, architecture templates, and strategic decision-making.
Commands include `arch-init`, `init`,
`war-room` (multi-expert deliberation with optional agent teams execution for
Full Council and Delphi modes),
and `mission` (unified lifecycle orchestrator with state detection
and session recovery).

### Cartograph (v1.11.0)
Codebase visualization through Mermaid Chart MCP.
Seven diagram skills (architecture, data-flow,
dependency-graph, workflow, class-diagram, call-chain,
code-communities), one `/visualize` command, and a
codebase-explorer agent.

### Conjure (v1.11.0)
Cross-model delegation and multi-agent coordination.
Skills like `gemini-delegation`
and `qwen-delegation` route tasks to specific models,
while `agent-teams` coordinates parallel Claude Code agents through a
filesystem-based protocol.

### Conserve (v1.11.0)
Context window usage and resource management.
Commands like `bloat-scan`
and `optimize-context` help developers understand token consumption.
Skills include `context-optimization`, `clear-context`,
and `cpu-gpu-performance`.

### Gauntlet (v1.11.0)
Developer reintegration through active recall and spaced
repetition. Extracts knowledge from codebases, generates
six challenge types (multiple choice, explain why, trace,
spot bug, dependency map, code completion), and gates
pre-commit workflows. Commands include `challenge`,
`onboard`, `progress`, `extract`, and `answer`. Includes
ML-enhanced answer scoring via a config-as-model pattern
(YAML coefficients, pure-Python dot product) with optional
ONNX Runtime inference through the oracle sidecar.

### Herald (v1.11.0)
Standalone notification system for Claude Code plugins.
Provides GitHub issue alerts and webhook support for
Slack, Discord, and generic endpoints.

### Hookify (v1.11.0)
Behavioral rules engine with markdown-based configuration.
Commands convert Python hooks to declarative rules (`from-hook`),
manage rule catalogs (`install`, `list`),
and configure rule activation (`configure`).

### Imbue (v1.11.0)
Review workflows. Offers commands for catchups,
reviews, and stewardship health checks
(`catchup`, `structured-review`, `stewardship-health`).
Skills include `proof-of-work`, `scope-guard`,
`rigorous-reasoning`, and `latent-space-engineering`.

### Leyline (v1.11.0)
Shared patterns and utilities library.
Allows for bulk plugin updates via `reinstall-all-plugins`.
Skills cover authentication,
error handling at service boundaries via `error-patterns`, agent crash
recovery via `damage-control`,
testing standards, cross-platform git forge detection via `git-platform`,
4-tier risk routing via `risk-classification`, stewardship principles,
and a `deferred-capture` contract (a `decision-journal` module) for
unified deferred-item filing.
The `git_platform` Python wrapper provides typed helpers
for `gh api` and `gh api graphql` calls. The `bootstrap`
helper centralizes cross-plugin `sys.path` setup so plugin
scripts can import shared modules without ad-hoc path
manipulation.

### Memory-Palace (v1.11.0)
Knowledge management organization. Commands include
`garden` (digital garden curation), `palace` (spatial
palace construction), `navigate` (cross-palace
lookup), `review-room` (PR-review capture), and
`skill-logs` (per-skill execution history). Skills
focus on knowledge intake and retrieval.

### Minister (v1.11.0)
GitHub issue management and initiative tracking.
Commands include `create-issue`, `close-issue`, and `update-labels`.
Skills provide release health gates and initiative pulse dashboards.

### Oracle (v1.11.0)
ONNX Runtime inference sidecar for the plugin ecosystem.
Runs an HTTP daemon in an isolated Python 3.11+ venv
provisioned by uv, serving model inference on localhost.
Other plugins discover the daemon via `daemon.port` in
oracle's data directory, `oracle-<marketplace>/`, a sibling
of their own. Explicit opt-in activation:
installing the plugin does nothing until the user runs
`/oracle:setup`. Provides the `setup` command and a
`sidecar-status` skill.

### Parseltongue (v1.11.0)
Python development utilities. Includes tools for analyzing tests
and profiling performance (`analyze-tests`, `run-profiler`).
Skills support async programming and packaging.

### Pensive (v1.11.0)
Code review and analysis framework.
Provides specific review commands for various languages
and domains, such as `api-review`, `rust-review`, and
`bug-review`. Includes `safety-critical-patterns` for
NASA Power of 10 rules and `tiered-audit` for
three-tier escalation analysis.

### Phantom (v1.11.0)
Computer use toolkit for driving desktop environments
through Claude's vision and action API. Provides
screenshot capture, mouse/keyboard control, and an
autonomous agent loop via the `desktop-pilot` agent.

### Sanctum (v1.11.0)
Git workflow automation.
Handles tasks from commit message generation to PR reviews with mandatory code
quality analysis. Commands include `fix-pr`, `merge-docs`,
and `update-dependencies`. Hooks include a PostToolUse deferred-item watcher
and a Stop hook that sweeps the session ledger to file GitHub issues.

### Scribe (v1.11.0)
Documentation quality enforcement.
Commands include `doc-polish` (interactive editing),
`doc-generate` (documentation generation), `style-learn` (style profiling),
`session-replay` (session GIF recording), and `session-to-post`
(session blog post conversion).
AI content detection and accuracy validation are handled by the `slop-hunter`
and `doc-verifier` agents respectively.
Skills detect AI-generated content markers (`slop-detector`),
learn writing styles (`style-learner`),
generate human-quality documentation (`doc-generator`),
convert sessions to blog posts (`session-to-post`),
write technical tutorials (`tech-tutorial`),
and replay sessions as GIFs (`session-replay`).
The `slop-detector` skill ships with eight modules
covering identity-and-voice leaks, hallucination
detection, stub-and-deferral handling, document
economy, evidence-backed claims, vocabulary patterns,
empirical baseline calibration, and a
cleanup-workflow walkthrough. The `anti-goals`
module guards against over-correction.

### Scry (v1.11.0)
Terminal and browser session recording.
Supports creating media assets with commands like `record-browser`
and `record-terminal`.

### Spec-Kit (v1.11.0)
Specification-driven development.
Offers a suite of commands for planning, specifying,
and implementing features based on strict requirements.

### Egregore (v1.11.0)
Autonomous agent orchestrator for development lifecycles.
Commands include `summon` (spawn sessions), `dismiss`
(terminate), `status` (check progress),
`install-watchdog` and `uninstall-watchdog` (crash
recovery). Skills cover session spawning with budget
management (`summon`), pre-merge validation
(`quality-gate`), and watchdog lifecycle management.

### Tome (v1.11.0)
Multi-source research plugin for code archaeology,
community discourse, academic literature, the open web, and TRIZ
cross-domain analysis.
Commands include `research` (multi-source research),
`dig` (code archaeology), `cite` (citation management),
and `export` (output formatting).
Skills cover `code-search`, `discourse`, `papers`,
`synthesize`, and `triz` (cross-domain inventive
problem solving).

## API Quality Assessment

Plugins are validated by `ruff`, `mypy`, and `bandit` in CI. The
`make validate-all` target runs the same gates locally. Directory
structure is verified by `abstract:validate-plugin` and the
`/sanctum:update-plugins` audit. Current focus: normalizing command
naming across plugins and clarifying export patterns for cross-plugin
dependencies.

## Enterprise Configuration (2.1.51+)

Managed settings can be deployed through multiple
channels:

| Platform | Mechanism | Path |
|----------|-----------|------|
| macOS | plist (MDM) | `com.anthropic.claudecode` domain |
| Windows | Registry | `HKLM\SOFTWARE\Policies\ClaudeCode` |
| All | File-based | See table below |

**File-based managed settings locations:**

| OS | Path |
|----|------|
| macOS | `/Library/Application Support/ClaudeCode/` |
| Linux/WSL | `/etc/claude-code/` |
| Windows | `C:\Program Files\ClaudeCode\` |

**Settings precedence** (highest to lowest):
1. Server-managed (remote)
2. MDM/OS-level policies (plist, HKLM registry)
3. File-based `managed-settings.json`
4. Command line arguments
5. Local project settings (`.claude/settings.local.json`)
6. Shared project settings (`.claude/settings.json`)
7. User settings (`~/.claude/settings.json`)

Managed-only settings (enforced by IT) include
`allowManagedPermissionRulesOnly`,
`allowManagedHooksOnly`, `allowManagedMcpServersOnly`,
`strictKnownMarketplaces`, `blockedMarketplaces`, and
`disableBypassPermissionsMode`.

## Related Documents

- [Plugin Development Guide](plugin-development-guide.md)
- [Skill Integration Guide](skill-integration-guide.md)
- [Plugin Dependencies](plugin-dependencies.md)
