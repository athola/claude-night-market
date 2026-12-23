# abstract

Meta-skills for AI coding agents - skill authoring, quality evaluation,
and Claude Code hook development as an extra.

## Overview

The abstract plugin provides tools for building, evaluating,
and maintaining agent skills and plugins. It's the toolkit for plugin
developers.

Twelve of its skills work with any coding agent that reads SKILL.md
files (Claude Code, Codex, OpenClaw, Cursor and others). The four hook
skills (`hook-authoring`, `hook-scope-guide`, `hooks-eval-playbook`,
`rules-eval-playbook`) and the hooks are Claude Code extras. The hooks
run the skill-improvement loop: skill-run logging, stability
monitoring, daily learnings aggregation and posting learnings to GitHub
Discussions.

## Installation

In Claude Code:

```bash
/plugin install abstract@claude-night-market
```

## Skills

| Skill | Description | When to Use |
|-------|-------------|-------------|
| `skill-authoring` | TDD methodology with Iron Law enforcement | Creating new skills with quality standards |
| `hook-authoring` | Security-first hook development | Building safe, effective hooks |
| `modular-skills` | Modular design patterns | Breaking large skills into modules |
| `rules-eval-playbook` | Claude Code rules validation | Auditing `.claude/rules/` for frontmatter, glob patterns, and content quality |
| `skills-eval-playbook` | Skill quality assessment | Auditing skills for token efficiency |
| `scaffolding-audit` | Frontier-model fit and skill benchmark evidence | Pruning process prose; reading a skills on/off benchmark |
| `self-improve-playbook` | Mine the previous session transcript into tested harness fixes | After a session, or to consolidate several with `--dream` |
| `hooks-eval-playbook` | Hook security scanning | Verifying hook safety |
| `escalation-governance` | Model escalation decisions | Deciding when to escalate models |
| `methodology-curator` | Expert framework curation | Grounding skills in proven methodologies |
| `subagent-testing` | Subagent test patterns | Testing subagent interactions |

## Commands

| Command | Description |
|---------|-------------|
| `/aggregate-logs` | Build LEARNINGS.md from skill execution logs |
| `/analyze-skill` | Get modularization recommendations |
| `/context-report` | Context optimization report |
| `/create-command` | Scaffold new command |
| `/create-hook` | Scaffold hook with security-first design |
| `/create-skill` | Scaffold new skill with best practices |
| `/evaluate-skill` | Record qualitative feedback on a skill execution |
| `/hooks-eval` | Detailed hook evaluation |
| `/improve-skills` | Implement skill improvements from logs and evaluations |
| `/make-dogfood` | Analyze and enhance Makefiles |
| `/plugin-review` | Tiered plugin quality review: branch, pr, release |
| `/promote-discussions` | Promote highly voted Discussions to Issues |
| `/rules-eval` | Evaluate Claude Code rules quality |
| `/self-improve` | Reflect on the previous session and land graded harness fixes |
| `/skills-eval` | Run skill quality assessment |
| `/test-skill` | Skill testing with TDD methodology |
| `/validate-hook` | Validate hook compliance |
| `/validate-plugin [path]` | Check plugin structure against requirements |

## Agents

| Agent | Description |
|-------|-------------|
| `meta-architect` | Designs plugin ecosystem architectures |
| `plugin-validator` | Validates plugin structure |
| `session-reflector` | Read-only reviewer for the self-improve workflow |
| `skill-auditor` | Audits skills for quality and compliance |

## Hooks

The hooks are Claude Code extras and load only on that install path.

| Hook | Type | Description |
|------|------|-------------|
| `homeostatic_monitor.py` | PostToolUse | Reads stability gap metrics, queues degrading skills for auto-improvement; the verdict line reaches the session only with `ABSTRACT_SKILL_ADVICE=1` |
| `aggregate_learnings_daily.py` | UserPromptSubmit | Daily learning aggregation into LEARNINGS.md |
| `pre_skill_execution.py` | PreToolUse | Skill execution tracking; with `ABSTRACT_SKILL_ADVICE=1`, also recalls experience-library exemplars into context |
| `skill_execution_logger.py` | PostToolUse | Skill metrics logging |

## Insight Engine

The insight engine transforms raw skill execution metrics
into diverse findings posted to GitHub Discussions. Four
trigger points feed a pluggable lens architecture through a
deduplication registry.

Posting is opt-in: nothing reaches GitHub unless
`ABSTRACT_GITHUB_POSTING=1` is set. Without it the Stop hook
still runs the lenses, files findings in the memory palace and
saves its metrics snapshot, and `post_review_insights.py`
prints the findings it parsed.

### Architecture

```
Stop Hook (lightweight) ──┐         /pr-review ──┐
Scheduled agent (deep) ───┤         /fix-pr ─────┤
/code-refinement ─────────┘                      │
        │                                        │
        v                                        v
  insight_analyzer.py              post_review_insights.py
  (loads lenses,                   (parses review markdown,
   runs analysis)                   already-curated findings)
        │                                        │
        └────────────┬───────────────────────────┘
                     v
              InsightRegistry
              (content-hash dedup, 30-day expiry)
                     │
                     v
            post_insights_to_discussions.py
            (posts to "Insights" category)
```

Two paths converge at the registry. The lens-driven path
(hooks and scheduled agents) runs analysis to produce
findings from raw metrics. The direct path (review
commands) skips analysis because the review markdown
already contains curated findings; `post_review_insights.py`
just parses blockers and non-blocking notes and forwards
them to the registry.

### Lenses

Four built-in lightweight lenses run on every Stop hook:

| Lens | What it detects |
|------|-----------------|
| TrendLens | Degradation or improvement over time |
| PatternLens | Shared failure modes across skills |
| HealthLens | Unused skills, orphaned hooks, config drift |
| DeltaLens | Changes since the last posted snapshot |

LLM-augmented lenses (BugLens, OptimizationLens,
ImprovementLens) run in the scheduled agent only.

Custom lenses drop into `scripts/lenses/` and auto-discover
via the `LENS_META` + `analyze()` convention.

### Deduplication

Findings pass through four layers before posting:

1. **Content hash**: deterministic SHA-256 from type, skill,
   and summary prevents re-posting identical findings.
2. **Snapshot diff**: DeltaLens compares current metrics to
   the last snapshot and only surfaces changes.
3. **Staleness expiry**: hashes expire after 30 days so
   persistent problems resurface with fresh data.
4. **Semantic dedup**: Jaccard similarity against existing
   Discussions links related findings or skips near-duplicates.

### Insight Types

| Type | Prefix | Source |
|------|--------|--------|
| Trend | `[Trend]` | Script |
| Pattern | `[Pattern]` | Script |
| Bug Alert | `[Bug Alert]` | Agent |
| Optimization | `[Optimization]` | Agent |
| Improvement | `[Improvement]` | Agent |
| PR Finding | `[PR Finding]` | PR review |
| Health Check | `[Health Check]` | Script |

### Learning Post Enrichment

Phase 6a `[Learning]` posts (a separate path from the
Insight pipeline above) are enriched by
`discussion_enrichment.py`, which runs the same analysis
lenses against `LEARNINGS.md` to embed recommendations
into the discussion body and clusters error logs into
named failure modes. This surfaces actionable patterns
inline rather than leaving readers to interpret raw
metrics.

See ADR 0007 for the GitHub Discussions integration
design and the palace bridge for cross-plugin knowledge
flow.

## Self-Adapting System

A closed-loop system that monitors skill health and auto-triggers improvements:

1. `homeostatic_monitor.py` checks stability gap after each Skill invocation
2. Skills with gap > 0.3 are queued in `improvement_queue.py`
3. After 3+ flags, the `skill-improver` agent runs automatically
4. `skill_versioning.py` tracks changes via YAML frontmatter
5. `rollback_reviewer.py` creates GitHub issues if regressions are detected
6. `experience_library.py` stores successful trajectories for future context

Cross-plugin dependency:
reads stability metrics from memory-palace's `.history.json`.

## Usage Examples

### Create a New Skill

```bash
/create-skill

# The agent will:
# 1. Use brainstorming for idea refinement
# 2. Apply TDD methodology
# 3. Generate skill scaffold
# 4. Create tests
```

### Evaluate Skill Quality

```bash
Skill(abstract:skills-eval-playbook)

# Scores skills on:
# - Token efficiency
# - Documentation quality
# - Trigger clarity
# - Modular structure
```

### Validate Plugin Structure

```bash
/validate-plugin /path/to/my-plugin

# Checks:
# - plugin.json structure
# - Required files present
# - Skill format compliance
# - Command syntax
```

## Best Practices

### Skill Design

1. **Single Responsibility**: Each skill does one thing well
2. **Clear Triggers**: Include "Use when..." in descriptions
3. **Token Efficiency**: Keep skills under 2000 tokens
4. **TodoWrite Integration**: Output actionable items

### Hook Security

1. **No Secrets**: Never log sensitive data
2. **Fail Safe**: Default to allowing operations
3. **Minimal Scope**: Request only needed permissions
4. **Audit Trail**: Log decisions for review
5. **Agent-Aware (2.1.2+)**:
   SessionStart hooks receive `agent_type` to customize context

## Superpowers Integration

When superpowers is installed:

| Command | Enhancement |
|---------|-------------|
| `/create-skill` | Uses `brainstorming` for idea refinement |
| `/create-command` | Uses `brainstorming` for concept development |
| `/create-hook` | Uses `brainstorming` for security design |
| `/test-skill` | Uses `test-driven-development` for TDD cycles |

## Related Plugins

- **leyline**: Infrastructure patterns abstract builds on
- **imbue**: Review patterns for skill evaluation
