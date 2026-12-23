# Hook Types Overview

Claude Code hook lifecycle events and their use cases. Hooks intercept specific moments in the session to inject context, validate actions, or transform outputs.

## Quick Reference (Claude Code 2.1.50)

### Lifecycle Hooks
- **Setup**: One-time plugin initialization
- **SessionStart**: Session initialization, context setup
- **SessionEnd**: Session cleanup, metrics collection
- **Stop**: Graceful shutdown, final logging

### Tool Execution Hooks
- **PreToolUse**: Validation, logging, state management
- **PostToolUse**: Result processing, metrics, cleanup
- **PostToolUseFailure**: Error handling, fallback (2.1.20+)

### Permission Hooks
- **PermissionRequest**: Auto-approve/deny patterns

### Communication Hooks
- **UserPromptSubmit**: Input validation, routing
- **Notification**: System notification forwarding (2.1.20+)

### Agent Coordination Hooks
- **SubagentStart**: Track agent spawns (2.1.20+)
- **SubagentStop**: Collect results, cleanup
- **TeammateIdle**: Work assignment (2.1.33+).
  Supports `{"continue": false}` to stop teammate
  (2.1.69+).
- **TaskCompleted**: Task chaining (2.1.33+).
  Supports `{"continue": false}` to stop teammate
  (2.1.69+).

### Configuration Hooks
- **ConfigChange**: React to settings changes (2.1.49+)
- **InstructionsLoaded**: Augment instructions (2.1.33+)

### Context Hooks
- **PreCompact**: Preserve critical context before compaction

### Worktree Hooks (2.1.50+, plugin fix 2.1.69+)
- **WorktreeCreate**: Initialize worktree state.
  Command-only (no Python SDK callback, no matchers).
  Must print absolute worktree path on stdout.
  Plugin-registered hooks were silently ignored before
  2.1.69. Now they fire correctly.
- **WorktreeRemove**: Cleanup worktree state.
  Command-only (no Python SDK callback, no matchers).
  Receives `worktree_path` in input. Cannot block
  removal. Plugin-registered hooks were silently
  ignored before 2.1.69. Now they fire correctly.

### ExitWorktree Tool (2.1.72+)

New built-in tool to leave an `EnterWorktree` session
mid-conversation. Parameters:

- `action` (required): `"keep"` (leave worktree on disk)
  or `"remove"` (delete worktree and branch)
- `discard_changes` (optional, default false): required
  `true` when action is `"remove"` and the worktree has
  uncommitted files or unmerged commits

Restores the session CWD and clears CWD-dependent
caches (system prompt, memory files, plans). Hooks can
match on `ExitWorktree` in `PreToolUse`/`PostToolUse`.

**Worktree isolation fixes (2.1.72+)**: Task tool
resume now correctly restores CWD in worktree sessions.
Background task notifications include `worktreePath`
and `worktreeBranch` fields.

### HTTP Hooks (2.1.63+)

Hooks can POST JSON to a URL instead of running shell
commands. Use `"type": "http"` with a `"url"` field.
The hook POSTs the standard hook input as JSON and
expects a standard hook response JSON body. Useful for
enterprise/sandboxed environments where shell execution
is restricted. See `Skill(abstract:hook-authoring)` for
full configuration details.

### Hook Event Fields: agent_id and agent_type (2.1.69+)

All hook events now include an `agent_id` field for
subagent sessions and an `agent_type` field for both
subagent sessions and `--agent` invocations. Use these
fields to distinguish which agent triggered the hook
and to implement agent-specific hook logic.

```json
{
  "session_id": "sess_abc",
  "hook_event_name": "PreToolUse",
  "agent_id": "backend@my-team",
  "agent_type": "implementer",
  "tool_name": "Bash",
  "tool_input": { "command": "make test" }
}
```

Status line hooks also gain a `worktree` field
(2.1.69+) containing `name`, `path`, `branch`, and
`originalRepoDir` when running in a `--worktree`
session.

### Cron Scheduling Tools (2.1.71+)

Three new built-in tools for scheduled tasks:
`CronCreate`, `CronList`, and `CronDelete`. Hooks can
match on these tool names in `PreToolUse` and
`PostToolUse` events. The `/loop` command uses
`CronCreate` internally.

**CronCreate parameters:**

- `cron` (string, required): Standard 5-field cron
  expression in local timezone
  (`minute hour day-of-month month day-of-week`)
- `prompt` (string, required): The prompt to enqueue
  at each fire time
- `recurring` (boolean, default true): true = fire on
  every cron match until deleted or auto-expired.
  false = fire once then auto-delete (one-shot reminders)
- `durable` (boolean, default false): true = persist to
  `.claude/scheduled_tasks.json` and survive restarts.
  false = in-memory only, dies when session ends

**CronList**: No parameters. Returns all tasks with IDs.

**CronDelete**: Takes `id` (string) from CronCreate.

**Scheduling behavior:**

- Sessions hold up to 50 tasks
- Recurring tasks auto-expire after 7 days
- Tasks fire only while the REPL is idle (not mid-query)
- Jitter: recurring tasks fire up to 10% of their period
  late (max 15 min). One-shot tasks at :00/:30 fire up
  to 90s early. Prefer off-minute scheduling to spread
  API load.
- Disable entirely with `CLAUDE_CODE_DISABLE_CRON=1`.
  As of 2.1.72, this also stops scheduled jobs
  mid-session (previously only prevented new jobs).

### Bash Auto-Approval Expansion (2.1.71+)

Added to the default bash auto-approval allowlist:
`fmt`, `comm`, `cmp`, `numfmt`, `expr`, `test`,
`printf`, `getconf`, `seq`, `tsort`, and `pr`. These
are standard POSIX text/math utilities that execute
without permission prompts. Hooks using
`PermissionRequest` should account for these commands
no longer triggering permission events.

### Heredoc Permission Fix (2.1.71+)

Compound bash commands containing heredoc commit
messages no longer trigger false-positive permission
prompts. This fixes the common pattern:

```bash
git commit -m "$(cat <<'EOF'
feat: my commit message
EOF
)"
```

Previously this could prompt for permission even when
`Bash(git commit *)` was in the allow list.

### Bash Auto-Approval Expansion (2.1.72+)

Added to the auto-approval allowlist: `lsof`, `pgrep`,
`tput`, `ss`, `fd`, and `fdfind`. These read-only
system inspection and file-finding utilities no longer
trigger `PermissionRequest` events.

### Skill Hook Double-Fire Fix (2.1.72+)

Skill hooks no longer fire twice per event when a
hooks-enabled skill is invoked by the model. Previously,
both the skill's hooks and the plugin's hooks would
fire for the same event, producing duplicate log
entries and sometimes double-counting metrics.

### Hooks Fixes (2.1.72+)

- `transcript_path` now points to the correct directory
  for resumed (`--continue`) and forked (`/fork`)
  sessions. Previously it pointed to the original
  session's transcript.
- The agent prompt is no longer silently deleted from
  `settings.json` on every settings write.
- `PostToolUse` block reason no longer displays twice.
- Async hooks now receive stdin when using
  `bash read -r` (previously stdin was closed).

### CLAUDE.md Comment Hiding (2.1.72+)

HTML comments (`<!-- ... -->`) in CLAUDE.md files are
hidden from Claude when auto-injected into context.
Comments remain visible when read with the Read tool.
This means CLAUDE.md comments can contain human-only
notes without consuming context tokens.

### Permission Rule Matching Fixes (2.1.72+)

- Wildcard rules now match commands with heredocs,
  embedded newlines, or no arguments
- `sandbox.excludedCommands` works with env var
  prefixes (e.g., `FOO=bar command`)
- "Always Allow" no longer suggests overly broad
  prefixes for nested CLI tools
- Deny rules apply to all command forms

### Parallel Tool Call Cascade Fix (2.1.72+)

Failed `Read`, `WebFetch`, or `Glob` no longer cancels
sibling parallel tool calls. Only `Bash` errors
cascade. This improves reliability of parallel agent
dispatch and multi-file reading operations.

### Security: Workspace Trust (2.1.51+)

Hook commands that emit `statusLine` or `fileSuggestion`
now require workspace trust acceptance in interactive
mode. Untrusted hooks cannot execute these commands
until the user has accepted workspace trust. If your
hook outputs status line updates or file suggestions,
test it in both trusted and untrusted workspace contexts.

## Hook Selection Guide

| Use Case | Recommended Hook | Why |
|----------|------------------|-----|
| Log all tool calls | PreToolUse | Captures before execution |
| Track execution time | Pre and PostToolUse | Measure duration |
| Validate inputs | UserPromptSubmit | Before processing |
| Handle tool errors | PostToolUseFailure | Error-specific handling |
| Auto-approve tools | PermissionRequest | Bypass permission dialog |
| Initialize session | SessionStart | One-time setup |
| Cleanup resources | SessionEnd/Stop | Guaranteed cleanup |
| Multi-agent coordination | TeammateIdle/TaskCompleted | Agent team workflows |
| React to config | ConfigChange | Settings-driven behavior |

## See Complete Guide

The complete hook types guide includes:
- Detailed lifecycle diagrams
- Complete code examples for each hook type
- Advanced patterns and combinations
- Performance considerations
- Migration guides

See `Skill(abstract:hook-authoring)` for the full hook development guide and examples.

## Hook Event Types

Quick reference for the events most plugins use. Every event also
receives the common fields (`session_id`, `transcript_path`, `cwd`,
`hook_event_name`, and `permission_mode` where it applies). The full
roster of 35 events is `plugins/abstract/src/abstract/hook_events.py`,
and each event's input is in code.claude.com/docs/en/hooks.

Two matcher facts decide whether a tool hook fires at all:

- On macOS, Linux and WSL the Glob and Grep tools are absent by default.
  Claude searches with `find` and `grep` through Bash. A hook matching
  only `Grep|Glob` never fires there. Match `Bash` as well
  (code.claude.com/docs/en/tools-reference#glob-tool-behavior).
- PreToolUse never sees a skill's injected `` !`cmd` `` shell lines. To
  cover those, register the guard on `PreSkillShellCommand` too (2.1.332
  or later), matcher `Bash|PowerShell`. Add `onFailure: "block"` only when
  a crashed guard must stop the skill from loading. hookify's
  `rule_guard.py` registers matcher `Bash` without it on purpose. Its
  rules are advisory, and a crash there lets the skill load
  (`plugins/hookify/tests/test_rule_guard_hook.py` pins this). An older
  harness warns about the unknown event in a settings file.

| Event | Trigger Point | Parameters | Common Use Cases |
|-------|--------------|------------|------------------|
| **PreToolUse** | Before tool execution | `tool_name`, `tool_input`, `tool_use_id` | Validation, filtering, input transformation |
| **PostToolUse** | After a tool succeeds | `tool_name`, `tool_input`, `tool_response` | Logging, metrics, `updatedToolOutput` to replace the result |
| **PostToolUseFailure** | After a tool fails | `tool_name`, `tool_input`, `error` | Failure logging; the exit code is the first line of `error` |
| **UserPromptSubmit** | User sends message | `prompt` | Context injection, content filtering |
| **PermissionRequest** | Permission dialog shown | `tool_name`, `tool_input`, `permission_suggestions` | Auto-approve/deny with custom logic |
| **Notification** | Claude Code sends notification | `message`, `title`, `notification_type` | Custom notification handling |
| **Stop** | Main turn ends | `stop_hook_active`, `last_assistant_message`, `background_tasks`, `session_crons` | Final checks; read `background_tasks` before blocking |
| **SubagentStop** | Subagent completes | `agent_id`, `agent_type`, `agent_transcript_path`, `last_assistant_message` | Result processing, aggregation |
| **TeammateIdle** | Teammate agent becomes idle | `teammate_name`, `team_name` | Work assignment, load balancing |
| **TaskCompleted** | Task marked complete | `task_id`, `task_subject`, `task_description` | Coordination, chaining, reporting |
| **PreCompact** | Before context compact | `trigger`, `custom_instructions` | State preservation, checkpointing |
| **SessionStart** | Session starts/resumes | `source`, `model`, `agent_type` | Initialization, context loading |
| **SessionEnd** | Session terminates | `reason` | Cleanup, final logging |
| **WorktreeCreate** | Agent worktree created | `name` | Custom VCS setup, symlink .venv, pre-populate caches |
| **WorktreeRemove** | Agent worktree removed | `worktree_path` | Cleanup temp files, teardown worktree-scoped resources |

### SessionStart Input Schema (Claude Code 2.1.2+)

The SessionStart hook receives JSON input via stdin with these fields:

```json
{
  "session_id": "abc123",
  "source": "startup",
  "agent_type": "my-agent"
}
```

Fields: `source` is one of `"startup"`, `"resume"`, `"clear"`, or `"compact"`. `agent_type` is populated when the `--agent` flag is used.

**`agent_type` field**: When Claude Code is launched with `--agent my-agent`, this field contains the agent name. Use it for agent-specific initialization:

```python
# Python example: Agent-aware SessionStart hook
input_data = json.loads(sys.stdin.read())
agent_type = input_data.get("agent_type", "")

if agent_type in ["code-reviewer", "quick-query"]:
    # Skip heavy context injection for lightweight agents
    print(json.dumps({"hookSpecificOutput": {"additionalContext": "Minimal context"}}))
else:
    # Full initialization for implementation agents
    print(json.dumps({"hookSpecificOutput": {"additionalContext": full_context}}))
```

```bash
# Bash example: Agent-aware SessionStart hook
HOOK_INPUT=$(cat)
AGENT_TYPE=$(echo "$HOOK_INPUT" | jq -r '.agent_type // empty')

case "$AGENT_TYPE" in
    code-reviewer|quick-query)
        echo '{"hookSpecificOutput": {"additionalContext": "Minimal context"}}'
        ;;
    *)
        echo '{"hookSpecificOutput": {"additionalContext": "Full context"}}'
        ;;
esac
```
