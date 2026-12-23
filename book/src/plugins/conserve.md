# conserve

Resource optimization and performance monitoring for context window management.

## Overview

Conserve helps you work efficiently within your coding agent's context
limits. Its skills teach context and token management in any agent that
loads skills (Claude Code, Codex, Cursor and others). In Claude Code, it
also loads optimization guidance at session start and adds hooks and a
context band for monitoring and reducing context usage.

## Installation

In Claude Code:

```bash
/plugin install conserve@claude-night-market
```

## Skills

| Skill | Description | When to Use |
|-------|-------------|-------------|
| `context-optimization` | MECW principles, 50% context rule, findings-format, memory-tiers, session-routing modules | When context usage > 30% |
| `token-conservation` | Token usage strategies and quota tracking | Session start, before heavy loads |
| `cpu-gpu-performance` | Resource monitoring and selective testing | Before builds, tests, or training |
| `mcp-code-execution` | MCP patterns for data pipelines | Processing data outside context |
| `bloat-detector` | Detect bloated documentation, dead code, dead wrappers | During documentation reviews, code cleanup |
| `clear-context` | Context window management strategies | When approaching context limits |
| `action-first-output` | Action-first turn shaping: action leads, steps numbered, state restated | When the reader wants ADHD-friendly output |

## Commands

| Command | Description |
|---------|-------------|
| `/bloat-scan` | Detect code bloat, dead code, and dead wrapper scripts |
| `/filter-log` | Suggest tier-1 filter commands for a log file before any compression or paste |
| `/unbloat` | Remove detected bloat with progressive analysis |
| `/optimize-context` | Analyze context window usage and recommend reductions |
| `/ai-hygiene-audit` | Audit codebase for AI-generated code quality issues (vibe coding, Tab bloat, slop) |
| `/elegant-code-review` | Review the current working diff against the elegant-code decision ladder and propose deletions, honoring the negligence floor |

## Agents

| Agent | Description |
|-------|-------------|
| `context-optimizer` | Autonomous context optimization and MECW compliance |

## Hooks

Hooks and the context band (`hooks/context-band.tsx`) are Claude Code
extras. Other agents use the skills without them.

| Hook | Type | Description |
|------|------|-------------|
| `session-start.sh` | SessionStart | Loads conservation guidance at startup |

## Usage Examples

### Context Optimization

```bash
/optimize-context

# Analyzes:
# - Current context usage
# - Token distribution
# - Compression opportunities
# - MECW compliance
```

### Manual Skill Invocation

```bash
Skill(conserve:context-optimization)

# Provides:
# - MECW principles
# - 50% context rule
# - Compression strategies
# - Eviction priorities
```

## Bypass Modes

In Claude Code, control conservation behavior via an environment variable
that the SessionStart hook reads:

| Mode | Command | Behavior |
|------|---------|----------|
| Normal | `claude` | Full conservation guidance |
| Quick | `CONSERVATION_MODE=quick claude` | Skip guidance for fast processing |
| Deep | `CONSERVATION_MODE=deep claude` | Extended resource allowance |

### Examples

```bash
# Quick mode for simple tasks
CONSERVATION_MODE=quick claude

# Deep mode for complex analysis
CONSERVATION_MODE=deep claude
```

## Key Thresholds

### Context Usage

| Level | Usage | Action |
|-------|-------|--------|
| LOW | < 30% | Normal operation |
| MODERATE | 30-50% | Consider optimization |
| CRITICAL | > 50% | Optimize immediately |

### Token Quotas

- **5-hour rolling cap**: Prevents burst usage
- **Weekly cap**: validates sustainable usage
- **Check status**: Use `/status` to see current usage

## MECW Principles

Minimum Effective Context Window strategies:

1. **Summarize Early**: Compress large outputs before they accumulate
2. **Load on Demand**: Fetch file contents only when needed
3. **Evict Stale**: Remove information no longer relevant
4. **Prioritize Recent**: Weight recent context higher than old

## Optimization Strategies

### For Large Files

```bash
# Don't load entire file
# Instead, use targeted reads
Read file.py --offset 100 --limit 50
```

### For Search Results

```bash
# Limit search output
Grep --head_limit 20
```

### For Git Operations

```bash
# Use stats instead of full diffs
git diff --stat
git log --oneline -10
```

## CPU/GPU Performance

The `cpu-gpu-performance` skill monitors resource usage:

```bash
Skill(conserve:cpu-gpu-performance)

# Provides:
# - Baseline establishment
# - Resource monitoring
# - Selective test execution
# - Build optimization
```

## MCP Code Execution

For processing data too large for context:

```bash
Skill(conserve:mcp-code-execution)

# Patterns for:
# - External data processing
# - Pipeline optimization
# - Result summarization
```

## Superpowers Integration

| Command | Enhancement |
|---------|-------------|
| `/optimize-context` | Uses `condition-based-waiting` for smart optimization |

## Related Plugins

- **leyline**: Provides MECW pattern implementations
- **abstract**: Uses conservation for skill optimization
- **conjure**: Delegates to external services when context limited
