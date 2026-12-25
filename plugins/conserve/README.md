# Conservation

Context, token and resource management for any coding agent (Claude Code,
Codex, Cursor and others). The hooks and context band are Claude Code extras.

## Quick Start

```bash
# Scan for code bloat
/bloat-scan --level 2

# Remediate identified bloat (with approval)
/unbloat --from-scan report

# Check for AI-generated code issues
/ai-hygiene-audit

# Invoke context optimization skill
Skill(conserve:clear-context)
```

## Overview

Conservation manages token usage
and session efficiency through resource monitoring and optimization.
The plugin follows the Maximum Effective Context Window (MECW) principle,
which maintains context pressure below 50% to preserve response quality.
It identifies technical debt, eliminates response bloat,
and provides strategies for codebase discovery to reduce the total token
footprint.

## Workflow Optimization

MCP patterns process data at the source to avoid transmitting large datasets
into the context window.
Progressive loading fetches modules only when needed to keep the session
footprint small. When context pressure exceeds 80%,
the `clear-context` skill saves the session state
and transitions to a fresh context window via subagent delegation.

## Commands

### `/bloat-scan`

Identifies dead code, duplication, and documentation bloat.
Targeted analysis (level 2) can focus on specific areas,
while detailed audits (level 3) generate a full report.
It targets large files, code older than 6 months, unused dependencies,
and duplicates.

### `/unbloat`

Executes remediation by deleting, refactoring,
or consolidating code with user approval.
It includes a dry-run mode for previewing changes
and can use existing scan reports for execution.

### Safeguards

`/unbloat` creates backup branches
and requires interactive approval for all modifications.
It runs verification tests after changes and rolls back if failures occur.
File operations use `git rm` and `git mv` to maintain project history.

### `/ai-hygiene-audit`

Detects AI-specific code quality issues such as tab-completion bloat (repeated
similar blocks), one function name with different bodies in several files,
"vibe coding" patterns (massive single commits), and happy-path-only tests.
It identifies problematic live code that traditional bloat detection might miss.

### `/filter-log`

Inspects a log file, classifies it into one of four shapes
(JSONL, timestamped plaintext, stack trace, unstructured), and
recommends the smallest tier-1 filter (`tail`, `head`, `rg`,
`jq`, `awk`) that still answers the question. Supports
`--apply` to execute the recommended filter, `--tokens` to
measure the `tiktoken` delta, and `--lines N` to override the
line budget. Stops at tier 1 by design and refers to the
`log-debugging-hygiene` module for tier 3 compression options.
The filter-first thesis is anchored on a reproducible benchmark
where `tail -n 100` beats logs-tokenizer compression by 25
percentage points on the committed `intake_queue.jsonl` fixture.

## Agents

| Agent | Purpose | Tools | Model |
|-------|---------|-------|-------|
| `bloat-auditor` | Orchestrates bloat detection scans. | Bash, Grep, Glob, Read, Write | Sonnet |
| `unbloat-remediator` | Executes bloat remediation workflows. | Bash, Grep, Glob, Read, Write, Edit | Sonnet/Opus |
| `ai-hygiene-auditor` | Detects AI-generated code quality issues. | Bash, Grep, Glob, Read | Sonnet |
| `context-optimizer` | Assesses and optimizes MECW. | Read, Grep | Sonnet |
| `continuation-agent` | Continues work from session state checkpoints. | Read, Write, Edit, Bash, Glob, Grep | default |

## Skills

The `bloat-detector` skill uses three tiers of analysis,
from heuristic-based checks to deep audits with full tooling.
`clear-context` persists session state across context windows.
`context-optimization` carries the compression choice in its
`compression-strategies` module (clear and catchup, continuation agent,
archive and summarize, or delegate to subagent).
`response-compression` eliminates filler words, hedging language,
and hype words, saving between 150 and 350 tokens per response.
`action-first-output` shapes each turn so the first line is a runnable
action, work is numbered, and position is restated every turn. It
overrides `response-compression` on trailing next actions and progress
markers. The skill's Precedence table carries the resolution and the
token arithmetic behind it. Ported from ayghri/i-have-adhd (MIT).
`decisive-action` uses a reversibility/ambiguity matrix to determine when to
proceed autonomously versus asking for clarification.
`elegant-code` guides minimal, elegant code via a decision ladder
(need-to-exist, already in this repo, stdlib, native, installed
dependency, a few lines) while
requiring full coverage of safety, performance, edge, and negative
cases. Its `/elegant-code-review` command audits the current diff against
that ladder.

## Token-Conscious Workflows

### Discovery Strategy

Use a three-tier approach for efficient discovery.
First, use the Language Server Protocol (LSP) for semantic queries to get
symbol-aware results in approximately 50ms.
If LSP is unavailable, use targeted file reads to maintain a focused context
window. As a secondary strategy,
use `ripgrep` via the `Grep` tool for text-based searches.
This approach reduces token usage by approximately 90% compared to broad
exploratory reading.

### STDOUT Verbosity Control

Verbose command output consumes context.
Use quiet or silent flags for package managers (npm,
pip) and test runners (pytest). Limit git logs and diffs using `--oneline`
or `--stat`. For file listings and search results,
use `head` to truncate output. If a command fails three times,
stop to verify assumptions
or consider a simpler approach instead of retrying further.

### Documentation Format

Agents read Markdown directly and do not read HTML.
Markdown has lower syntax overhead and is version-control friendly.
HTML should only be generated for external documentation sites
or web-based viewing.

## Hooks

The hooks below and the context band (`hooks/context-band.tsx`, which shows
context fill and prompt-cache reuse above the prompt) are Claude Code
extras. They run only where Claude Code plugin hooks run. The skills work
without them in any coding agent that loads skills.

### Setup Hook (Claude Code 2.1.10+)

Init tasks validate dependencies,
create the `.claude/` session state directory,
and persist the session state path.
Maintenance tasks clean backups older than 7 days
and rotate continuation audit logs.
Run `--init` after cloning and `--maintenance` periodically.

### PostToolUse Hook

Monitors tool output bloat for verbose tools (Bash, Read, Grep).
When cumulative output exceeds 100KB (~25K tokens),
it warns about context pressure.
This helps identify when tool outputs are consuming excessive context.

It also applies reversible compression (CCR) per output: any single
result at or above `CONSERVE_CCR_THRESHOLD` characters (default 25,000)
is archived to `.claude/context-archive/ccr-<hash>.txt`, and a one-line
note gives the model its retrieval handle. A Bash result that Claude Code
already saved to a file is skipped. Fetch the original, or a slice, on
demand with `scripts/context_retrieve.py <handle>`
(`--grep`, `--head`, `--tail`, `--lines`). The archive survives `/clear`
and other context resets, so a continuation agent can read it by handle
instead of re-running the command. See
`skills/context-optimization/modules/reversible-compression.md`.

### PreCompact Hook

Preserves critical context before compression operations (`/compact`
or automatic threshold compression).
Saves active file paths, key decisions, error patterns,
and pending work items to `.claude/context-archive/`.
This context can be recovered after compression.

### PermissionRequest Hook

Auto-approves safe patterns like read-only operations, search, and git status.
Auto-denies dangerous patterns such as recursive deletes on home/root,
privilege escalation (sudo), or pipe-to-shell commands.

## Thresholds

### Context Usage

Monitoring levels trigger actions based on context pressure: LOW (<40%),
WARNING (40-50%), CRITICAL (50-80%), and EMERGENCY (80%+).
At the EMERGENCY level, the Claude Code hook directs the agent to invoke
`Skill(conserve:clear-context)`,
which saves state to `.claude/session-state.md`
and spawns a continuation agent with fresh context.
The continuation agent resumes all remaining work rather than wrapping up.

### Context Measurement

In Claude Code, two methods are available depending on the use case. In
other agents, use the agent's own context readout:

| Method | Use Case | Accuracy | Speed |
|--------|----------|----------|-------|
| Tail-based turn counting | Real-time hooks | Approximate (last 800KB of JSONL) | Fast |
| CLI `/context` command | Headless/batch automation | Precise token breakdown | Slower |

For headless sessions, use `claude -p "/context" --verbose --output-format
json` to get precise token breakdowns.
See `/conserve:optimize-context` for full documentation.

## Requirements

Python 3.9+ for the scripts and hooks. The hooks and context band need
Claude Code; the skills work in any coding agent that loads skills.

## Stewardship

Ways to leave this plugin better than you found it:

- Context threshold levels (LOW, WARNING, CRITICAL,
  EMERGENCY) are an opportunity to add tuning guidance
  for projects with different context budgets
- The MECW principle could use a short worked example
  showing how 50% pressure maps to real token counts
- `/ai-hygiene-audit` detection patterns would benefit
  from additional examples of vibe-coding antipatterns
- Discovery strategy tiers (LSP, targeted reads, ripgrep)
  could include timing benchmarks from real sessions

See [STEWARDSHIP.md](../../STEWARDSHIP.md) for the full
stewardship principles guiding this project.
