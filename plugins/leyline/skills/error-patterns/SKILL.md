---
name: error-patterns
description: Classifies API and CLI failures (timeouts, 429s, 400s) and picks retry or recovery. Use when handling service errors.
alwaysApply: false
category: infrastructure
tags:
- errors
- error-handling
- recovery
- resilience
dependencies:
- service-registry
complexity: beginner
estimated_tokens: 650
---

# Error Patterns

## Overview

A classification and recovery table for failures that cross a trust
boundary: an external CLI, an HTTP API, the network, or a quota.
Defensive handling belongs at those boundaries, where a real recovery
path exists, and nowhere else. A failure inside code you control is a
bug: let it propagate with its stack trace and fix the cause.
Retrying it or substituting a default hides the bug and corrupts
state downstream.

## When To Use

- A delegated call (`conjure` providers) or API request returned an
  error and the caller needs a recovery decision
- Writing the error path of code that calls an external service

## When NOT To Use

- An exception raised by your own code: propagate it
- Recovering a broken agent session, worktree, or merge: use
  `Skill(leyline:damage-control)`
- Tracking quota before it runs out: use
  `Skill(leyline:service-registry)`, whose quota-management module
  owns the thresholds

## Classify First

Four categories. Each one decides what recovery may do.

| Category | Meaning | Recovery |
|----------|---------|----------|
| Transient | The same request may succeed later | Retry with backoff, bounded |
| Resource | A rate limit or quota is spent | Wait for the stated reset, or route to another provider |
| Configuration | Credentials, model name, or setup is wrong | Stop and tell the user the one command that fixes it |
| Permanent | The request itself is wrong | Stop and report. Retrying cannot help |

### By HTTP status

| Status | Category |
|--------|----------|
| 401, 403 | Configuration |
| 404 | Configuration (wrong model or endpoint) |
| 400, 422 | Permanent |
| 429 | Resource |
| 500, 502, 503, 504 | Transient |

### By provider error

| Provider | Error | Category |
|----------|-------|----------|
| Gemini | `RESOURCE_EXHAUSTED` | Resource |
| Gemini | `INVALID_ARGUMENT` | Permanent |
| Gemini | `PERMISSION_DENIED` | Configuration |
| Gemini | `DEADLINE_EXCEEDED` | Transient |

The Gemini rows are Google RPC status names. A 400 whose message says
the input is too long or exceeds the context window is Permanent for
that request: retrying it unchanged fails the same way. Shrink or
split the input, or route it to a provider with a larger window.

An error that matches no row is unclassified. Treat it as Permanent
and report it with the raw message. Retrying an unknown error by
default is how a misconfiguration turns into a retry storm against a
paid API.

## Recovery Rules

- **Bound every retry.** Three attempts with exponential backoff is
  the default. Honor a `Retry-After` value when the service sends one.
- **Report a degraded result as degraded.** When a provider is down
  and the work continues on another provider or with partial input,
  the result says which provider ran and what was skipped. A degraded
  result presented as complete is a silent fallback: it hides the
  outage from whoever reads the result.
- **Name the fix for Configuration errors.** Give the exact command
  or variable, for example `codex login` or `QWEN_API_KEY`, rather
  than "check your configuration". conjure records each provider's
  login command as `login_hint` in
  `plugins/conjure/scripts/delegation_services.py`.
- **Salvage a partial batch.** When some delegated tasks succeed and
  others fail, keep and commit the successes, retry the failures with
  fresh context, and report which is which.
- **Escalate after two failed recoveries.** The agent that hit the
  error tries first. After two attempts the lead agent reassigns or
  replaces it. A third failure, or a Configuration error the agent
  cannot fix, goes to the human with the state and a recommended
  action.
- **Keep the raw error.** Log the provider's message and status
  beside the category, so a misclassification can be found later.

## Exit Criteria

- [ ] Each handled error is assigned one of the four categories, and
  unmatched errors are treated as Permanent
- [ ] Retries apply only to Transient errors and stop after a stated
  bound
- [ ] Any result produced on a secondary provider or partial input
  names the provider used and what was skipped
- [ ] Configuration errors name the command or variable that fixes them
- [ ] No handler catches an exception raised by your own code to
  substitute a default
