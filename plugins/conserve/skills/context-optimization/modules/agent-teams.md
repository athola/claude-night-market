---
name: agent-teams
description: |
  Experimental agent teams compared with plain subagent
  delegation: when to use each, known limitations, hook events,
  and sub-agent spawning restrictions.
category: conservation
---

# Agent Teams Module

## Agent Teams (Experimental, Claude Code 2.1.32+)

Claude Code 2.1.32 introduces **agent teams** as a research preview for
multi-agent collaboration. This is a different coordination model
from plain subagent delegation, which most coding agents offer. Agent
teams are a Claude Code feature; elsewhere, use subagent dispatch.

**Enable**: Set `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`

### Agent Teams vs Subagent Dispatch

| Aspect | Subagent Dispatch | Agent Teams (Experimental) |
|--------|--------------------|-----------------------------|
| **Coordination** | Parent dispatches, collects results | Lead assigns, teammates message each other |
| **Communication** | One-way (parent to child, result back) | Bidirectional (lead↔teammates, teammate↔teammate) |
| **State** | Independent context per subagent | Shared task list, message passing |
| **Parallelism** | Up to 10 concurrent tasks | Lead and multiple teammates |
| **Resume** | Sessions resumable | No resume with in-process teammates |
| **Nesting** | Subagents can spawn subagents | No nested teams |

### When to Use Agent Teams

- Complex multi-step projects where subtasks have **interdependencies**
- Workflows requiring **real-time coordination** between workers
- Situations where one agent's output directly feeds another's input

### When to Stick with Subagent Dispatch

- Independent, parallelizable subtasks (map-reduce patterns)
- Simple delegation with clear input-to-output contracts
- Workflows that need session resumption reliability

### Known Limitations

- **No session resumption**: `/resume` does not restore in-process teammates
- **Task status lag**: Teammates may not mark tasks complete; check manually if
  stuck
- **One team per session**: Clean up before starting a new team
- **Token-intensive**: Agent teams consume more tokens than
  plain subagent delegation

### Recommendation

Use plain subagent dispatch for production workflows. Consider agent teams for
exploratory, complex coordination scenarios where inter-agent communication adds
clear value. Monitor the experimental feature for stabilization before migrating
critical workflows.

### Agent Teams Hook Events (Claude Code 2.1.33+)

Two new hook events enable tighter coordination in agent teams workflows:

- **`TeammateIdle`**: Triggered when a teammate agent becomes idle. Use for
  dynamic work assignment: detect when a teammate finishes and assign new work
  without polling.
- **`TaskCompleted`**: Triggered when a task finishes execution. Use for
  pipeline coordination: chain tasks, aggregate results, or trigger follow-up
  work automatically.

These complement Claude Code's subagent result metrics (2.1.30+) for
data-driven orchestration.
Example use case: a `TaskCompleted` hook that logs efficiency metrics and
triggers the next pipeline stage.

### Sub-Agent Spawning Restrictions (Claude Code 2.1.33+)

Agent `tools` frontmatter now supports `Task(agent_type)` syntax to restrict
which sub-agents can be spawned:

```yaml
# Agent can only spawn these specific sub-agents
tools:
  - Read
  - Bash
  - Grep
  - Task(code-reviewer)
  - Task(test-runner)
```

**Benefits**:

- Prevents uncontrolled delegation chains and scope creep
- Enforces pipeline discipline in multi-stage workflows
- Improves security by limiting agent capabilities

**Recommendation**: Add `Task(agent_type)` restrictions to pipeline agents
(e.g., `sanctum/workflow-improvement-*`) and orchestrator agents that should
only delegate to specific workers. Agents without `Task` in their tools list
cannot spawn sub-agents at all. This is already the case for most ecosystem
agents.

## Integration

- **Task delegation**: `subagent-coordination` covers the Task-tool
  patterns this module is compared against
