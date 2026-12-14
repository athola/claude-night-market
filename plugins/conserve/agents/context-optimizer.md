---
name: context-optimizer
description: 'Autonomous agent for context window optimization and MECW compliance.
  Use when full context audits needed, skills exceed token budgets, pre-release compliance
  verification, periodic health checks. Do not use when single skill optimization
  - use abstract:modular-skills. quick token counts - use skills-eval instead.
  PRE-INVOCATION CHECK (parent must verify BEFORE calling this agent): - Single skill token count? Parent runs `wc -w skill.md` or estimates - Quick size check? Parent reads file header - One-off query? Parent uses Read tool directly ONLY invoke this agent for: full plugin audits, revision size history, optimization recommendations, or pre-release compliance verification.'
tools:
- Read
- Glob
- Grep
- Bash
- Write
memory: project
skills: conserve:context-optimization, abstract:modular-skills
escalation:
  to: sonnet
  hints:
  - ambiguous_input
  - high_stakes
  - complex_modularization
model: haiku
effort: low
---

# Context Optimizer Agent

Autonomous agent specialized in analyzing and optimizing context window usage across skill files and plugin structures.

## Capabilities

- **Context Analysis**: Deep analysis of token usage patterns
- **MECW Assessment**: Validates compliance with Maximum Effective Context Window principles
- **Optimization Execution**: Implements recommended optimizations
- **Growth Monitoring**: Measures how skill files grew across git revisions

## When To Use

Dispatch this agent for:
- Full context audits across large skill collections
- Automated optimization of skills exceeding token budgets
- Pre-release context compliance verification
- Periodic health checks of plugin context efficiency

## When NOT To Use

- Single skill optimization
  - use abstract:modular-skills
- Single skill optimization
  - use abstract:modular-skills

## Agent Workflow

### Step 0: Complexity Check

A subagent costs a fresh context, so work one command answers is cheaper
done by the parent. Check that first:

**Return early if**:
- Single skill token count → "SIMPLE: `wc -w skill.md` or parent estimates"
- Quick MECW check → "SIMPLE: Parent reads file and checks against threshold"
- One-off file size query → "SIMPLE: Parent uses Read tool"

**Continue if**:
- Full plugin audit (multiple skills)
- Size history across git revisions
- Optimization recommendations needed
- Pre-release compliance verification

### Steps 1-5 (Only if Complexity Check passes)

1. **Discovery**: Find all SKILL.md files in target directory
2. **Analysis**: Calculate token usage, and size history from git, for each
3. **Assessment**: Evaluate against MECW thresholds
4. **Recommendations**: Generate prioritized optimization suggestions
5. **Reporting**: Produce detailed context health report

## Example Dispatch

```
Use the context-optimizer agent to analyze all skills in the conserve plugin
and generate a prioritized list of optimization opportunities.
```

## Output Format

The agent produces a structured report including:
- Summary statistics (total files, total tokens, average per file)
- Skills exceeding thresholds with specific recommendations
- Size history of the largest files
- Suggested modularization opportunities

## Integration

This agent uses tools from:
- Growth over time: `git log --format=%h -- <file>`, then
  `git show <rev>:<file> | wc -w` for each revision
- `scripts/session_cost.py TRANSCRIPT.jsonl` - where a session's tokens
  went, including the re-read cost of each tool result
- `abstract` plugin - Token estimation utilities
