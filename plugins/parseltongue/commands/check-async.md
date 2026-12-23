---
name: check-async
description: Analyze Python async code for correctness, patterns, and potential issues.
---

# Check Async Command

Runs parseltongue's async detectors over a file or a directory and reports
what each one found, as JSON.

## Usage

```
/check-async [PATH]
```

PATH defaults to the current directory. The command runs:

```bash
uv run --project "${CLAUDE_PLUGIN_ROOT}" parseltongue analyze-async <PATH>
```

It takes no other options.

## Output

One JSON object per file. A directory run wraps them as
`{"files": {"<relative path>": {...}}}` and exits 1 if any file failed to
parse. Each report carries one key per detector:

| Key | What it reports |
|-----|-----------------|
| `async_functions` | Every `async def`, with its line, parameters and number of awaits |
| `blocking_patterns` | Blocking calls such as `time.sleep` inside async code, with the replacement |
| `missing_awaits` | Coroutine calls made without `await`, by function and line |
| `error_handling` | Per-function `try` coverage and caught exception types |
| `timeout_analysis` | `asyncio.wait_for` use, the timeout value, and whether the timeout error is caught |
| `resource_management` | Classes that open or close a session, and whether they clean up in a context manager or `finally` |
| `concurrency_patterns` | `gather` and `create_task` use, and the operations run concurrently |
| `race_conditions` | Module-level containers written by subscript in async functions, and class attributes with no `asyncio.Lock` |

## Reading the result

The detectors read the AST and do not run the code, so a finding is a place
to look rather than a verdict. Check each one against the code, and fix the
ones that hold using the patterns in `Skill(parseltongue:python-async)`.
