# Model Optimization Guide

Recommendations for which Claude models to use for different plugin tasks.

## Model Selection Framework

| Model | Use For | Latency | Cost | Context |
|-------|---------|---------|------|---------|
| **Haiku** (Haiku 5.5) | Validation, formatting, lookup, counting | Fastest | Lowest | 1M |
| **Sonnet** (Sonnet 5.5) | Moderate analysis, code generation, summaries | Fast | Medium | 1M |
| **Opus** (Opus 5.5) | Deep reasoning, architecture, creative tasks | Moderate | High | 1M |
| **Fable** (Fable 5.2) | Long-running agents where a miss is expensive | Moderate | Highest | 1M |

The aliases resolve to these models from Claude Code 2.1.321 on. Input
costs $0.10, $2, $4, and $8 per million tokens in that order, Haiku
rising to $0.50 on prompts over 100K tokens, and output costs five times
input on every row. All four take up to 128k output tokens. Opus 5.5
and Haiku 5.5 default to `medium` effort, Sonnet 5.5 and Fable 5.2 to
`high`, and every current model accepts `low`, `medium`, `high`,
`xhigh`, and `max`. Sources, deprecations, and the previous generation
are in `docs/knowledge-corpus/anthropic-model-roster.md`, and the tier
each agent pins is in `docs/agent-model-matrix.md`.

### Opus 4.6 Capabilities (history, Claude Code 2.1.32+)

These notes record what Opus 4.6 introduced. The table above is current
where the two disagree, on effort levels and output limits included.

- **Adaptive Thinking**: `thinking: {type: "adaptive"}` lets Claude decide when and how deeply to think
- **Effort Controls**: 3 levels (`low` ○, `medium` ◐, `high` ●) trade reasoning depth against speed/cost. `max` removed in 2.1.72. Set via `/effort` command (2.1.76+), `/model` menu, `--effort` CLI flag, or `CLAUDE_CODE_EFFORT_LEVEL` env var
- **128K Max Output**: Opus 4.6 default 64k tokens (2.1.77+, was 32k), upper bound 128k for both Opus 4.6 and Sonnet 4.6. Override via `CLAUDE_CODE_MAX_OUTPUT_TOKENS`
- **Server-Side Compaction**: Automatic context summarization on the API side, which lets a conversation continue past the context limit
- **1M Context Window (GA, 2.1.75+)**: Default for Opus 4.6 on Max/Team/Enterprise plans with no extra usage required. Opt out with `CLAUDE_CODE_DISABLE_1M_CONTEXT=1`

### Effort Controls as an Alternative to Model Escalation

Opus 5.5 defaults to **medium effort**, and Claude Code
starts a newly released model at its own default
(2.1.280). Opus 4.6 had the same default from 2.1.68.
Medium effort balances speed and thoroughness for most
tasks.

| Approach | When to Use | Trade-off |
|----------|-------------|-----------|
| **Haiku→Sonnet→Opus** | Cost-sensitive workflows, high-volume automation | Cheapest per-token, but model switching adds complexity |
| **Opus@low→@medium→@high** | Quality-sensitive workflows, complex orchestration | Higher per-token cost, but simpler single-model pipeline |
| **Hybrid** | Mixed workloads | Haiku for deterministic tasks, Opus with effort controls for reasoning tasks |

Change effort via `/effort` (2.1.76+), `/model` menu,
or type **"ultrathink"** in your prompt to enable high
effort for the next turn.

**Opus 4/4.1 removed (2.1.68+)**: No longer available
on the first-party API. Users with these models pinned
are automatically migrated to Opus 4.6.

**Sonnet 4.5 → 4.6 migration (2.1.69+)**: Sonnet 4.5
users on Pro/Max/Team Premium are automatically migrated
to Sonnet 4.6. Agent `model` frontmatter referencing
Sonnet resolves transparently. The `--model` flags for
`claude-opus-4-0` and `claude-opus-4-1` now correctly
resolve to Opus 4.6 instead of deprecated versions.

**PowerShell tool (2.1.84+, Windows preview)**: Opt-in
via `CLAUDE_CODE_USE_POWERSHELL_TOOL=1`. Auto-detects
`pwsh.exe` (7+) with fallback to `powershell.exe` (5.1).
No sandboxing. Permission required.

**Model capability env vars (2.1.84+)**: For third-party
providers:
`ANTHROPIC_DEFAULT_{OPUS,SONNET,HAIKU}_MODEL_SUPPORTED_CAPABILITIES`
(comma-separated: `effort`, `max_effort`, `thinking`,
`adaptive_thinking`, `interleaved_thinking`). Plus
`_MODEL_NAME` and `_MODEL_DESCRIPTION` for `/model`
picker. Only takes effect on Bedrock/Vertex/Foundry.

**`effort` frontmatter for skills/commands (2.1.80+)**:
The `effort` field in skill and command frontmatter
overrides the session effort level when that skill is
active. Options: `low`, `medium`, `high`, `max` (Opus
4.6 only). Reverts to session level on completion. This
provides skill-level effort routing.

**Agent frontmatter: `effort`, `maxTurns`,
`disallowedTools` (2.1.78+)**: Plugin-shipped agents
support effort level override, turn limits, and tool
restrictions. Security: `hooks`, `mcpServers`, and
`permissionMode` are NOT supported for plugin agents.

**`--bare` flag for scripted use (2.1.81+)**: Skips
hooks, LSP, plugins, skills, auto-memory, OAuth, and
CLAUDE.md loading. Fastest startup for CI and Agent SDK
workflows. Requires `ANTHROPIC_API_KEY`. Will become
default for `-p` in a future release.

**Output token limits increased (2.1.77+)**: Opus 4.6
default max output raised to **64k tokens** (was 32k
due to a code check for `opus-4-5` but not `opus-4-6`).
Upper bound for both Opus 4.6 and Sonnet 4.6 raised to
**128k tokens** (was 64k). Previously, with 32k output
cap and 31,999 thinking tokens at high effort, only
~769 tokens remained for actual code output. Now ~32k
tokens available even at high thinking budgets. Override
via `CLAUDE_CODE_MAX_OUTPUT_TOKENS`. Note: increasing
this value reduces the effective context window available
before auto-compaction triggers.

**`/effort` slash command (2.1.76+)**: Direct effort
control via `/effort low`, `/effort medium`,
`/effort high`, `/effort auto`. Previously, effort was
only adjustable via the `/model` menu, `--effort` CLI
flag, or `CLAUDE_CODE_EFFORT_LEVEL` env var. Status
indicator shows current level next to the spinner.

**Model fallback notifications visible (2.1.76+)**:
When Claude Code falls back from one model to another
(e.g., Opus to Sonnet due to rate limits), the
notification is now always visible instead of hidden
behind verbose mode. Uses human-friendly model names
(e.g., "Opus 4.6" instead of `claude-opus-4-6-20260301`).

**Adaptive thinking non-standard model fix (2.1.76+)**:
Non-standard model strings (Bedrock ARNs, Vertex names,
gateway IDs) that don't match known adaptive-thinking-
capable patterns now fall back to standard thinking mode
instead of sending `thinking: {type: "adaptive"}` and
getting rejected. Users can also use
`CLAUDE_CODE_DISABLE_ADAPTIVE_THINKING=1` as a
workaround.

**Context limit fix with `model:` frontmatter
(2.1.76+)**: Skills with `model:` frontmatter (e.g.,
`model: sonnet`) no longer trigger spurious "Context
limit reached" errors on 1M sessions. The context limit
check now uses the session's actual window size, not the
frontmatter model's default (200K).

**1M context default for Max/Team/Enterprise (2.1.75+)**:
Opus 4.6 now defaults to a 1M token context window on
Max, Team, and Enterprise plans with no extra usage or
configuration required. Model aliases `opus[1m]` and
`sonnet[1m]` remain available for explicit selection on
other plans. Opt out with `CLAUDE_CODE_DISABLE_1M_CONTEXT=1`
to disable 1M context and remove 1M variants from the
model picker. Media capacity expands to 600 images or
PDF pages (was 100). Pricing unchanged: $5/$25 per
million tokens for Opus 4.6, $3/$15 for Sonnet 4.6.

**Full model IDs in agent frontmatter (2.1.74+)**:
Agent definitions now accept full model IDs (e.g.,
`claude-opus-4-6`, `claude-opus-4-5-20251101`) in the
`model:` frontmatter field and `--agents` JSON config.
Previously, only aliases (`opus`, `sonnet`, `haiku`)
worked; full model IDs were silently ignored, falling
back to the default. Agents now accept the same model
values as `--model`: aliases, full IDs, and
provider-specific strings (Bedrock ARNs, Vertex names,
Foundry deployments).

**Default Opus 4.6 on third-party providers (2.1.73+)**:
Bedrock, Vertex, and Microsoft Foundry now default to
Opus 4.6 (was Opus 4.1). Subagent model aliases
(`model: opus`/`sonnet`/`haiku`) now resolve correctly
on all providers. Previously they were silently
downgraded to older versions on Bedrock/Vertex/Foundry.

### `modelOverrides` Setting (2.1.73+)

Maps model picker entries to custom provider model IDs
(Bedrock inference profile ARNs, Vertex version names,
Foundry deployment names). Configure in settings.json:

```json
{
  "modelOverrides": {
    "claude-opus-4-6": "arn:aws:bedrock:us-east-2:123456789012:application-inference-profile/opus-46-prod",
    "claude-sonnet-4-6": "arn:aws:bedrock:us-east-2:123456789012:application-inference-profile/sonnet-46-prod"
  }
}
```

When a user selects a model in `/model`, Claude Code
sends the mapped provider ID. Versions without an
override fall back to the built-in provider model ID
or startup-discovered inference profiles.

Use `modelOverrides` when your organization routes
different model versions to specific inference profiles.
Complements `ANTHROPIC_DEFAULT_OPUS_MODEL` and similar
env vars, but supports multi-version routing in a single
config.

Enterprise admins can combine `modelOverrides` with
`availableModels` (managed/policy settings) to both
restrict model selection and route allowed models to
specific provider endpoints.

**Important**: pin model versions via
`ANTHROPIC_DEFAULT_OPUS_MODEL`,
`ANTHROPIC_DEFAULT_SONNET_MODEL`, and
`ANTHROPIC_DEFAULT_HAIKU_MODEL` before deploying to
users. Without pinning, a Claude Code update that
changes the alias target can silently break users whose
accounts don't have the new version enabled.

The hybrid approach is recommended: use Haiku for Tier 1
deterministic tasks, and Opus with adaptive effort
for Tier 2/3 tasks that previously required
sonnet-to-opus escalation.

## Decision Flowchart

```
Is the task deterministic (same input → same output)?
├── YES → Use Haiku
└── NO ↓

Does it require subjective judgment or nuanced reasoning?
├── YES → Use Opus (effort: high)
└── NO ↓

Is it pattern matching with moderate complexity?
├── YES → Use Sonnet or Opus (effort: low/medium)
└── NO → Use Opus (default safe choice)
```

## Tier 1: Haiku Candidates (High Confidence)

These tasks are deterministic, rule-based, and don't require reasoning:

### Abstract Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `validate-plugin` | command | JSON schema validation, path checks |
| `context-report` | command | File metrics and statistics |
| `hooks-eval` | command | Static analysis checks |
| `validate-hook` | command | Compliance rule checking |

### Sanctum Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `commit-msg` | command | Conventional commit formatting |
| `version-updates` | skill | Semantic versioning rules |
| `git-workspace-review` | skill | Git status/diff parsing |

### Conservation Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `bloat-scan` | command | Git history metrics |
| `optimize-context` | command | Token budget calculations |
| `cpu-gpu-performance` | skill | Metrics collection |
| `token-conservation` | skill | Budget tracking |

### Parseltongue Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `run-profiler` | command | Profiling output parsing |
| `python-packaging` | skill | Template/config generation |
| `python-performance` | skill | Pattern reference lookup |

### Memory-Palace Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `navigate` | command | Search and retrieval |
| `knowledge-locator` | skill | Index lookup |

### Leyline Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `error-patterns` | skill | Pattern reference |
| `progressive-loading` | skill | Template application |
| `testing-quality-standards` (pytest-config module) | skill | Config generation |
| `service-registry` (quota and usage-logging modules) | skill | Quota calculations, log formatting |
| `decision-journal` (storage-templates module) | skill | Template generation |

### Archetypes Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| All `architecture-paradigm-*` | skills | Reference lookup (not design) |

### Imbue Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `proof-of-work` | skill | Evidence validation |
| `structured-output` | skill | Output formatting |

## Tier 2: Sonnet Candidates (Moderate Complexity)

These involve pattern analysis with some judgment but not deep reasoning:

### Abstract Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `analyze-skill` | command | Structure analysis (not design) |
| `create-skill` | command | Template generation phase only |

### Sanctum Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `git-catchup` | command | Change enumeration and basic summary |
| `prepare-pr` | command | PR template population |
| `update-docs` | command | Doc structure updates |
| `update-readme` | skill | README section updates |

### Imbue Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `catchup` | command | Change summary generation |
| `diff-analysis` | skill | Pattern categorization |

### Parseltongue Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `analyze-tests` | command | Coverage analysis |
| `check-async` | command | Pattern detection |
| `python-async` | skill | Pattern matching |
| `python-testing` | skill | Template application |

### Memory-Palace Plugin
| Component | Type | Rationale |
|-----------|------|-----------|
| `garden` | command | Curation workflow |
| `palace` | command | Structure creation |

## Tier 3: Keep on Opus (Deep Reasoning Required)

These require creative, architectural, or adversarial thinking:

### Pensive Plugin (ALL)
- All review commands require critical analysis
- `api-review`, `architecture-review`, `bug-review`, `math-review`, `rust-review`, `test-review`
- Deep domain expertise needed

### Spec-Kit Plugin (MOST)
- `specify`, `plan`, `clarify`, `tasks`, `analyze`, `constitution`, `implement`
- Architectural reasoning and design decisions

### Abstract Plugin
- `skill-authoring` - Behavioral psychology for effectiveness
- `hook-authoring` - Security reasoning for hook design
- `skills-eval` - Judgment-heavy quality assessment
- `hooks-eval` - Security/performance evaluation

### Imbue Plugin
- `review` - Evidence-driven critical thinking

### Memory-Palace Plugin
- `memory-palace-architect` - Architecture design

## Implementation Patterns

### Pattern 1: Agent with Explicit Model

When spawning agents for simple tasks:

```markdown
# In agent definition or when calling Task tool
Use model: haiku for this agent when:
- Task is validation or formatting
- Output is deterministic
- No subjective judgment needed
```

### Pattern 2: Hybrid Workflows

Split complex workflows into phases:

```
Phase 1 (Haiku): Gather data, validate inputs, format outputs
Phase 2 (Opus): Analyze, reason, decide
Phase 3 (Haiku): Format final output, generate reports
```

### Pattern 3: Escalation Path

```
Start with Haiku
├── If confidence < threshold → Escalate to Sonnet
│   └── If still uncertain → Escalate to Opus
└── Otherwise → Complete task
```

## Escalation Governance

Escalation (upgrading from a lower model to a higher one) must be principled, not convenient.

### Core Principle

**Escalation is for tasks that genuinely require deeper reasoning, not for "maybe a smarter model will figure it out."**

### Agent Schema

Agents declare escalation hints in frontmatter:

```yaml
model: haiku
escalation:
  to: sonnet                 # Suggested escalation target
  hints:                     # Advisory triggers (orchestrator may override)
    - security_sensitive     # Touches auth, secrets, permissions
    - ambiguous_input        # Multiple valid interpretations
    - novel_pattern          # No existing patterns apply
    - high_stakes            # Error would be costly
    - reasoning_required     # Needs judgment, not just pattern matching
```

### Escalation Hints Reference

| Hint | Description | Typical Use |
|------|-------------|-------------|
| `security_sensitive` | Task touches auth, secrets, permissions | Validation finding sensitive patterns |
| `ambiguous_input` | Multiple valid interpretations exist | Unclear requirements or specs |
| `novel_pattern` | No existing patterns apply | First-of-kind implementation |
| `high_stakes` | Error would be costly to fix | Production, breaking changes |
| `reasoning_required` | Needs judgment beyond pattern matching | Trade-off decisions |

### Orchestrator Authority

Hints are **advisory rules** - they should typically be followed, but the orchestrator can override based on broader context:

| Scenario | Orchestrator Action |
|----------|---------------------|
| Hint fires, context confirms complexity | Follow hint, escalate |
| Hint fires, task is actually simple | Override, stay at current model |
| No hint fires, orchestrator senses complexity | Override, escalate anyway |
| Hint suggests sonnet, opus is needed | Override target, go to opus |

### When NOT to Escalate

Escalation is never appropriate for:

| Anti-Pattern | Why It's Wrong | Correct Action |
|--------------|----------------|----------------|
| "Maybe smarter model will figure it out" | Thrashing, not reasoning | Investigate systematically |
| Multiple failed attempts | Wrong approach, not capability gap | Question your assumptions |
| Time pressure | Urgency ≠ complexity | Systematic is faster |
| "Just to be safe" | False safety, wastes resources | Assess actual complexity |

### Investigation Before Escalation

Before escalating, the agent/orchestrator must verify:

1. **Understanding**: Can articulate why current model is insufficient
2. **Investigation**: Systematic analysis was attempted
3. **Capability Gap**: Issue is reasoning depth, not knowledge or approach
4. **Proportionality**: Benefit justifies cost (latency, tokens, money)

See `skills/escalation-governance/SKILL.md` for the complete framework and pressure tests.

## Expected Impact

### Cost Reduction
- Tier 1 tasks (20+ components): ~70-80% cost reduction per invocation
- Tier 2 tasks (20+ components): ~40-50% cost reduction per invocation

### Latency Improvement
- Haiku: 2-5x faster response times
- Sonnet: 1.5-2x faster than Opus

### Quality Considerations
- Tier 1: No quality loss (deterministic tasks)
- Tier 2: Minimal quality impact with proper scoping
- Tier 3: Would significantly degrade quality - keep on Opus

## Monitoring Recommendations

Track these metrics after optimization:
1. Task success rate by model
2. Escalation frequency (Haiku → Opus)
3. User satisfaction with outputs
4. Cost per task category

## Context Management for Subagents

### Server-Side Compaction (Opus 4.6 / Claude Code 2.1.32+)

Opus 4.6 introduces **server-side context compaction**: the API
automatically summarizes earlier conversation parts when context approaches
the window limit. This is separate from Claude Code's client-side
auto-compaction and provides an additional safety net for long-running
workflows.

### Auto-Compaction (Claude Code 2.1.1+)

Subagent conversations automatically compact when context approaches the window limit. This is a system-level feature requiring no configuration. With 1M context (Opus GA), compaction triggers at ~800k tokens.

**Log signature**:
```json
{
  "isSidechain": true,
  "type": "system",
  "subtype": "compact_boundary",
  "compactMetadata": { "trigger": "auto", "preTokens": 167189 }
}
```

### Design Implications

| Consideration | Guidance |
|--------------|----------|
| **Long-running subagents** | Safe - won't crash at context limits |
| **State preservation** | Write critical state to files as well as the conversation |
| **Progress tracking** | Use TodoWrite or explicit checkpoints |
| **Context reliance** | Avoid depending on early conversation context for late decisions |

### Context Thresholds

| Usage | Behavior |
|-------|----------|
| < 80% (~128k) | Normal operation |
| 80-90% | Warning zone |
| > 90% | Compaction imminent |
| ~160k | Auto-compaction triggers |

See `conserve:context-optimization/modules/subagent-coordination` for detailed patterns.

## Migration Checklist

- [x] Identify agents that spawn for Tier 1 tasks
- [x] Add `model: haiku` parameter to those agents
- [x] Add `model: sonnet` parameter to Tier 2 agents
- [x] Add escalation hints to all optimized agents
- [x] Pin `model` and `effort` on every agent in the repository
- [x] Gate the pins in CI so new agents cannot ship unpinned
- [ ] Test with representative inputs
- [ ] Monitor for quality regressions
- [ ] Track escalation frequency

## Implemented Agents

The per-agent roster moved to `docs/agent-model-matrix.md` at the
repository root. That document is the single source of truth for which
tier each agent is in and why.

Do not re-list agents here. A partial copy in a second file is how the
previous version of this section came to claim that every pensive and
spec-kit agent ran on Opus after several of them had been retiered.

The matrix is enforced by two mechanisms:

- `scripts/check_agent_model_matrix.py` fails any agent that omits
  `model` or `effort`, pins a dated model ID, or uses a value outside
  the documented vocabulary. Wired into pre-commit and CI.
- `plugins/abstract/hooks/agent_dispatch_guard.py` denies an `Agent`
  dispatch that omits `subagent_type`, since that path inherits the
  session model no matter what the frontmatter says.
