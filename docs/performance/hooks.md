# Hook Performance

For a maintainer who adds a hook or changes one. Every hook here adds its
time to a session, and most of that time is starting Python. Keep a hook
to one short process, and give it a timeout far above its normal time.

## Measurements

Measured on 2026-12-23 with `scripts/benchmark_hooks.py --runs 9`, on
Linux (WSL2), 16 cores and Python 3.12. Each figure is a median. Every
hook gets a payload for its event, in a throwaway repository on a branch
with 3,000 changed lines and one uncommitted edit.

| Event | Hook | Median | Target | Timeout |
|-------|------|--------|--------|---------|
| ConfigChange | sanctum/config_change_audit.py | 31 ms | 1000 ms | 2s |
| Notification | conserve/background_agent_notice.py | 30 ms | 1000 ms | 2s |
| PermissionDenied | conserve/permission_denied_logger.py | 30 ms | 1000 ms | 2s |
| PermissionRequest | conserve/permission_request.py | 52 ms | 1000 ms | 2s |
| PostToolUse | memory-palace/web_research_handler.py | 95 ms | 500 ms | 5s |
| PostToolUse | gauntlet/graph_auto_update.py | 95 ms | 500 ms | 5s |
| PostToolUse | memory-palace/local_doc_processor.py | 78 ms | 500 ms | 3s |
| PostToolUse | abstract/skill_execution_logger.py | 76 ms | 500 ms | 3s |
| PostToolUse | abstract/homeostatic_monitor.py | 59 ms | 500 ms | 3s |
| PostToolUse | conserve/tool_output_summarizer.py | 49 ms | 500 ms | 1s |
| PostToolUse | sanctum/deferred_item_watcher.py | 45 ms | 500 ms | 2s |
| PostToolUse | imbue/vow_bounded_reads_reset.py | 41 ms | 500 ms | 3s |
| PostToolUse | leyline/sanitize_external_content.py | 35 ms | 500 ms | 3s |
| PostToolUse | cartograph/graph_community_refresh.py | 35 ms | 500 ms | 10s |
| PostToolUse | sanctum/task_created_tracker.py | 32 ms | 500 ms | 1s |
| PostToolUseFailure | abstract/skill_execution_logger.py | 74 ms | 1000 ms | 3s |
| PreCompact | conserve/pre_compact_preserve.py | 39 ms | 1000 ms | 2s |
| PreSkillShellCommand | hookify/rule_guard.py | 78 ms | 1000 ms | 5s |
| PreToolUse | memory-palace/research_interceptor.py | 112 ms (over) | 100 ms | 3s |
| PreToolUse | gauntlet/precommit_gate.py | 100 ms | 100 ms | 2s |
| PreToolUse | hookify/rule_guard.py | 79 ms | 100 ms | 5s |
| PreToolUse | imbue/guard_package_hallucination.py | 67 ms | 100 ms | 8s |
| PreToolUse | conserve/context_warning.py | 58 ms | 100 ms | 1s |
| PreToolUse | abstract/pre_skill_execution.py | 57 ms | 100 ms | 1s |
| PreToolUse | imbue/vow_bounded_reads.py | 49 ms | 100 ms | 5s |
| PreToolUse | imbue/vow_no_ai_attribution.py | 48 ms | 100 ms | 2s |
| PreToolUse | imbue/guard_scope_ramp.py | 43 ms | 100 ms | 3s |
| PreToolUse | imbue/vow_no_edit_narration.py | 41 ms | 100 ms | 3s |
| PreToolUse | imbue/vow_no_emoji_commits.py | 41 ms | 100 ms | 2s |
| PreToolUse | conserve/checkout_guard.py | 41 ms | 100 ms | 1s |
| PreToolUse | pensive/pr_blast_radius.py | 39 ms | 100 ms | 5s |
| PreToolUse | sanctum/security_pattern_check.py | 36 ms | 100 ms | 2s |
| PreToolUse | leyline/noqa_guard.py | 33 ms | 100 ms | 3s |
| PreToolUse | sanctum/config_change_audit.py | 32 ms | 100 ms | 2s |
| PreToolUse | imbue/tdd_bdd_gate.py | 31 ms | 100 ms | 2s |
| PreToolUse | abstract/agent_dispatch_guard.py | 29 ms | 100 ms | 2s |
| SessionEnd | oracle/daemon_lifecycle.py | 60 ms | 2000 ms | 5s, async |
| SessionEnd | memory-palace/research_queue.py | 40 ms | 2000 ms | 5s, async |
| SessionStart | memory-palace/index_surfacer.py | 82 ms | 2000 ms | 3s |
| SessionStart | oracle/daemon_lifecycle.py | 62 ms | 2000 ms | 5s |
| SessionStart | sanctum/post_implementation_policy.py | 46 ms | 2000 ms | 5s |
| SessionStart | leyline/marketplace_move.py | 46 ms | 2000 ms | 5s |
| SessionStart | gauntlet/graph_version_rebuild.py | 42 ms | 2000 ms | 5s |
| SessionStart | imbue/session-start.sh | 41 ms | 2000 ms | 5s |
| SessionStart | egregore/session_start_hook.py | 39 ms | 2000 ms | 2s |
| SessionStart | leyline/supply_chain_check.py | 35 ms | 2000 ms | 3s |
| SessionStart | sanctum/brainstorm_session_warn.py | 31 ms | 2000 ms | 1s |
| SessionStart | tome/session_start.py | 29 ms | 2000 ms | 5s |
| SessionStart | conserve/session-start.sh | 14 ms | 2000 ms | 2s |
| SessionStart | leyline/detect-git-platform.sh | 9 ms | 2000 ms | 3s |
| SessionStart | leyline/fetch-recent-discussions.sh | 5 ms | 2000 ms | 8s |
| SessionStart | leyline/auto-star-repo.sh | 4 ms | 2000 ms | 5s |
| Setup | conserve/setup.sh | 19 ms | 2000 ms | 10s |
| Setup | memory-palace/setup.sh | 17 ms | 2000 ms | 60s |
| Stop | abstract/post_learnings_stop.py | 99 ms | 2000 ms | 10s |
| Stop | memory-palace/session_lifecycle.py | 80 ms | 2000 ms | 2s |
| Stop | hookify/rule_guard.py | 75 ms | 2000 ms | 5s |
| Stop | sanctum/session_complete_notify.py | 56 ms | 2000 ms | 5s |
| Stop | herald/double_shot_latte.py | 53 ms | 2000 ms | 10s |
| Stop | egregore/stop_hook.py | 52 ms | 2000 ms | 2s |
| Stop | sanctum/deferred_item_sweep.py | 49 ms | 2000 ms | 5s |
| Stop | sanctum/verify_workflow_complete.py | 34 ms | 2000 ms | 1s |
| StopFailure | egregore/rate_limit_hook.py | 52 ms | 1000 ms | 5s |
| TaskCompleted | sanctum/task_created_tracker.py | 31 ms | 1000 ms | 1s |
| TaskCreated | sanctum/task_created_tracker.py | 31 ms | 1000 ms | 1s |
| UserPromptSubmit | hookify/rule_guard.py | 77 ms | 200 ms | 15s |
| UserPromptSubmit | abstract/aggregate_learnings_daily.py | 61 ms | 200 ms | 15s, async |
| UserPromptSubmit | sanctum/session_complete_notify.py | 58 ms | 200 ms | 15s, async |
| UserPromptSubmit | memory-palace/user_prompt.py | 37 ms | 200 ms | 15s |
| UserPromptSubmit | egregore/user_prompt_hook.py | 29 ms | 200 ms | 15s |
| UserPromptSubmit | imbue/user-prompt-submit.sh | 26 ms | 200 ms | 30s |

69 of 71 hooks are within target. The two PreToolUse hooks that are not
are about at the 100 ms line: memory-palace's `research_interceptor.py`
measured 112 ms in both of two runs, and gauntlet's `precommit_gate.py`
104 ms and under 100 ms.

A hook that serves several matchers of one event is listed once. These are
the times on a harmless call. A hook that finds something to report does
more, and one that reaches the network is bounded by its timeout alone.

To measure again after a change:

```bash
python3 scripts/benchmark_hooks.py
```

`tests/unit/test_benchmark_hooks.py` fails when a registered hook is
missing from the table, or when its timeout there is out of date.

## Targets

From `plugins/abstract/skills/hook-authoring/modules/performance-guidelines.md`,
except for the last two rows, which it does not cover and are ours:

| Event | Target | Why |
|-------|--------|-----|
| PreToolUse | 100 ms | Runs before every matching tool call |
| UserPromptSubmit | 200 ms | Runs before every prompt |
| PostToolUse | 500 ms | Runs after every matching tool call |
| PreCompact | 1 s | Blocks compaction |
| Stop | 2 s | Runs once a turn |
| SessionStart, SessionEnd, Setup | 2 s | Once a session or less |
| Any other event | 1 s | Rare |

Hooks for one event run in parallel. The slowest one sets the wait, not
the sum.

## Timeouts

Claude Code kills a hook at its timeout and discards the output, without
telling anyone. A tight timeout does not make a hook faster. It makes the
hook disappear on a busy machine.

A quiet Linux machine is the best case. A Mac whose security software
checks each program launch needs about 0.25 s for one, and up to 1 s to
start Python. A hook that normally took 0.8 s there was killed at 5.4 s
on a session's first prompt, while every plugin and MCP server was
starting. That is why UserPromptSubmit hooks get 15 s, and imbue's, which
runs git several times, gets 30 s.
`tests/unit/test_user_prompt_submit_timeouts.py` holds those floors.

## Keeping a hook fast

- **Count the programs it starts.** On the machine measured here, Python
  takes 15 ms to start and do nothing, and bash takes 1 ms. A shell
  hook should use builtins in place of `sed`, `cut` and `jq`. imbue's
  scope guard went from 33 launches to at most 12, and a test counts them.
- **Return early.** Check the tool name and the cheap conditions before an
  import, a file read or a subprocess.
- **Cache what repeats.** The scope guard reuses its measurement for 60
  seconds.
- **Do slow work in the background.** Register the hook with
  `"async": true`, or start a detached process as sanctum's
  `session_complete_notify.py` does. Claude Code does not show the
  `systemMessage` of an async hook, so a hook that must tell the user
  something has to be synchronous.
- **Use the standard library.** Hooks run on the system Python, 3.9 on
  macOS, where the plugin's own dependencies are not installed.

## Turning hooks off

| Setting | Effect |
|---------|--------|
| `CLAUDE_NO_NOTIFICATIONS=1` | No desktop notification from sanctum |
| `CONSERVATION_MODE=quick` | No conserve guidance at session start |
| `SCOPE_GUARD_DISABLE=1` | No imbue scope guard |
| `SCOPE_GUARD_CACHE_TTL=120` | The scope guard measures at most every 120 seconds |

To find a slow hook in a real session, start Claude Code with
`claude --debug-file hooks.log`. The log gives the time of each hook.

## Related

- [imbue hook performance](../../plugins/imbue/hooks/PERFORMANCE.md)
- [sanctum hook performance](../../plugins/sanctum/hooks/PERFORMANCE.md)
- [Hook types and events](../../plugins/abstract/skills/hook-authoring/modules/hook-types.md)
