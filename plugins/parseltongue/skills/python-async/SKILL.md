---
name: python-async
description: Finds blocking calls, missing awaits, timeouts, and races in asyncio and aiohttp code. Use for async concurrency, cancellation, or event loop errors.
globs: "**/*.py"
alwaysApply: false
category: async
tags:
- python
- async
- asyncio
- concurrency
tools: []
usage_patterns:
- async-api-development
- concurrent-io
complexity: intermediate
estimated_tokens: 550
---

# Async Python

## Overview

asyncio itself is documented well upstream. What this skill adds is
parseltongue's static analyzers, which read the AST of async code and
report the failure modes that cost the most to find at runtime: a
blocking call that stalls the event loop, a `wait_for` without a
timeout handler, shared state mutated across `await` points without a
lock. Run them on the code before reasoning about it by hand.

## When To Use

- Writing or reviewing code that uses `async def`, `await`, or asyncio
- An async service stalls, hangs, or loses updates under concurrency

## When NOT To Use

- CPU-bound slowness: use `Skill(parseltongue:python-performance)`
- Test structure for async code: use
  `Skill(parseltongue:python-testing)`, whose `async-testing` module
  covers pytest-asyncio

## Run the Analyzers

The CLI inventories async functions per file, with their parameters
and `await` count:

```bash
uv run --project plugins/parseltongue parseltongue analyze-async <path>
```

`plugins/parseltongue` is the plugin's place in a checkout. In an
install that is not a checkout, pass the installed plugin directory.

The checks are in `parseltongue.analysis.async_analysis`. Each takes
source text and returns a dict:

| Function | Reports |
|----------|---------|
| `detect_blocking_calls` | `time.sleep`, `requests.get` or `post`, and `open()` inside `async def` |
| `detect_missing_await` | calls to an `async def` from the same file whose result is never awaited. Library coroutines such as `asyncio.sleep` are not tracked |
| `analyze_timeouts` | `asyncio.wait_for` use and whether `TimeoutError` is handled |
| `detect_race_conditions` | subscripted module-level state (`cache[key]`) used in an `async def` with no lock, and classes with class attributes but no `asyncio.Lock` |
| `analyze_resource_management` | classes that create a session and never close it |
| `analyze_event_loop_usage` | `get_event_loop`, `new_event_loop`, and `get_running_loop` calls, and whether a created loop is closed |
| `suggest_improvements` | the findings above as before/after rewrites |

```bash
uv run --project plugins/parseltongue python -c "
import asyncio, json, sys
from parseltongue.analysis.async_analysis import suggest_improvements
print(json.dumps(asyncio.run(suggest_improvements(open(sys.argv[1]).read())), indent=2))
" path/to/module.py
```

The analyzers are pattern-based. An empty result means no known
pattern matched, not that the code is correct, so read the hot paths
regardless.

## Failure Modes Worth Checking by Hand

The analyzers do not cover these:

- `RuntimeError: no current event loop` comes from calling
  `asyncio.get_event_loop()` with no loop running. From sync code,
  start the program with `asyncio.run(main())`. Inside a coroutine,
  use `asyncio.get_running_loop()`.
- A blocking call the detector does not know, such as a sync database
  driver or `pathlib.Path.read_text`, still stalls the loop. Move it to
  `await asyncio.to_thread(fn, *args)`.
- A read-modify-write of a plain module variable across an `await`
  races even though no subscript is involved.

- A task created with `asyncio.create_task` and never stored is
  eligible for garbage collection mid-run. Keep a reference, or use
  `asyncio.TaskGroup` on 3.11 and later.
- `asyncio.gather` without `return_exceptions=True` cancels nothing
  when one task fails: the others keep running unobserved.
- Catching `asyncio.CancelledError` without re-raising it breaks
  cancellation and shutdown.
- `asyncio.TaskGroup` and `asyncio.timeout` need 3.11. In a plugin
  whose hooks must run on 3.9, check with
  `parseltongue check-compat <path> --target-version 3.9`.

## Exit Criteria

- [ ] `suggest_improvements` was run on each changed async module, and
  every reported blocking call or race is fixed or justified in the
  change description
- [ ] No `async def` in the change calls `time.sleep` or `requests`
- [ ] Every task from `create_task` is stored, awaited, or owned by a
  `TaskGroup`
- [ ] No handler swallows `CancelledError`
