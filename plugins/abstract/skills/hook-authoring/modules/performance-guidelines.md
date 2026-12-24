# Performance Guidelines for Hooks

Optimization techniques for writing fast, efficient hooks that don't degrade agent performance.

## Performance Principles

### Core Performance Rules

1. **Non-Blocking**: Use async/await, never block the event loop
2. **Fast Validation**: < 1s for PreToolUse hooks
3. **Async I/O**: Use async file/network operations
4. **Batch Operations**: Queue and batch writes
5. **Memory Efficient**: Don't accumulate unbounded state
6. **Fail Fast**: Early returns, quick validation

## Performance Budgets

### Hook Timing Targets

| Hook Type | Target | Maximum | Rationale |
|-----------|--------|---------|-----------|
| **PreToolUse** | < 100ms | 1s | Blocks tool execution |
| **PostToolUse** | < 500ms | 5s | Blocks output processing |
| **UserPromptSubmit** | < 200ms | 15s | Blocks message processing |
| **Stop** | < 2s | 10s | Final cleanup, less critical |
| **SubagentStop** | < 1s | 5s | May have multiple instances |
| **TeammateIdle** | < 1s | 5s | Agent teams coordination |
| **TaskCompleted** | < 1s | 5s | Task completion handling |
| **PreCompact** | < 1s | 3s | Blocks context compaction |

The target is how long the hook should take on a quiet machine. For
UserPromptSubmit, the maximum is the least `timeout` to declare: a hook
that takes 0.8 s was killed at 5.4 s while a session was starting, and a
killed hook's output is discarded.

### Measuring Hook Performance

```python
import time
from claude_agent_sdk import AgentHooks


class PerformanceMonitoringHooks(AgentHooks):
    """Monitor hook execution time."""

    def __init__(self):
        self._hook_timings = []

    async def on_pre_tool_use(self, tool_name: str, tool_input: dict) -> dict | None:
        """Measure validation time."""
        start = time.perf_counter()

        try:
            result = await self._validate(tool_input)
            return result

        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            self._hook_timings.append(
                {"hook": "pre_tool_use", "tool": tool_name, "duration_ms": duration_ms}
            )

            if duration_ms > 100:  # Warn if over target
                print(
                    f"[WARN]  Slow hook: {tool_name} validation took {duration_ms:.2f}ms"
                )

    async def on_stop(self, reason: str, result: Any) -> None:
        """Report hook performance."""
        if self._hook_timings:
            avg_time = sum(t["duration_ms"] for t in self._hook_timings) / len(
                self._hook_timings
            )
            max_time = max(t["duration_ms"] for t in self._hook_timings)

            print(f"\nHook Performance:")
            print(f"  Average: {avg_time:.2f}ms")
            print(f"  Maximum: {max_time:.2f}ms")
            print(f"  Total calls: {len(self._hook_timings)}")
```

## Non-Blocking Operations

### Async I/O

Always use async I/O for file and network operations:

```python
import asyncio
import aiofiles
from claude_agent_sdk import AgentHooks


class AsyncIOHooks(AgentHooks):
    """Use async I/O for performance."""

    async def on_post_tool_use(
        self, tool_name: str, tool_input: dict, tool_output: str
    ) -> str | None:
        """Log asynchronously without blocking."""
        #  BLOCKING (slow)
        # with open('log.txt', 'a') as f:
        #     f.write(f"{tool_name}\n")

        #  NON-BLOCKING (fast)
        async with aiofiles.open("log.txt", "a") as f:
            await f.write(f"{tool_name}\n")

        return None

    async def _fetch_config(self) -> dict:
        """Async HTTP request."""
        import aiohttp

        #  BLOCKING
        # import requests
        # return requests.get('http://api.example.com/config').json()

        #  NON-BLOCKING
        async with aiohttp.ClientSession() as session:
            async with session.get("http://api.example.com/config") as resp:
                return await resp.json()
```

### Background Tasks

Use background tasks for non-critical operations:

```python
import asyncio
from claude_agent_sdk import AgentHooks


class BackgroundTaskHooks(AgentHooks):
    """Offload work to background tasks."""

    def __init__(self):
        self._log_queue = asyncio.Queue()
        self._background_task = None

    async def on_post_tool_use(
        self, tool_name: str, tool_input: dict, tool_output: str
    ) -> str | None:
        """Queue log entry without blocking."""
        # Add to queue (fast, non-blocking)
        await self._log_queue.put(
            {
                "tool": tool_name,
                "timestamp": time.time(),
                "output_size": len(tool_output),
            }
        )

        # Start background writer if not running
        if self._background_task is None or self._background_task.done():
            self._background_task = asyncio.create_task(self._write_logs())

        return None

    async def _write_logs(self) -> None:
        """Background task to write logs."""
        while not self._log_queue.empty():
            try:
                entry = await asyncio.wait_for(self._log_queue.get(), timeout=1.0)

                # Write to file (in background)
                async with aiofiles.open("audit.log", "a") as f:
                    await f.write(json.dumps(entry) + "\n")

            except asyncio.TimeoutError:
                break

    async def on_stop(self, reason: str, result: Any) -> None:
        """validate background tasks complete."""
        if self._background_task and not self._background_task.done():
            await self._background_task
```

## Batch Operations

### Batch Writes

Batch multiple writes to reduce I/O overhead:

```python
import asyncio
import aiofiles
from claude_agent_sdk import AgentHooks


class BatchWriteHooks(AgentHooks):
    """Batch writes for efficiency."""

    def __init__(self, batch_size: int = 10, flush_interval: float = 5.0):
        self._batch: list[dict] = []
        self._batch_size = batch_size
        self._flush_interval = flush_interval
        self._last_flush = time.time()

    async def on_post_tool_use(
        self, tool_name: str, tool_input: dict, tool_output: str
    ) -> str | None:
        """Add to batch, flush when full."""
        self._batch.append({"tool": tool_name, "timestamp": time.time()})

        # Flush if batch is full or time elapsed
        should_flush = (
            len(self._batch) >= self._batch_size
            or time.time() - self._last_flush >= self._flush_interval
        )

        if should_flush:
            await self._flush_batch()

        return None

    async def _flush_batch(self) -> None:
        """Write entire batch at once."""
        if not self._batch:
            return

        # Write all entries in one operation
        async with aiofiles.open("audit.log", "a") as f:
            lines = "\n".join(json.dumps(entry) for entry in self._batch)
            await f.write(lines + "\n")

        # Clear batch
        self._batch.clear()
        self._last_flush = time.time()

    async def on_stop(self, reason: str, result: Any) -> None:
        """Flush remaining batch."""
        await self._flush_batch()
```

## Memory Management

### Bounded State

Never accumulate unbounded state:

```python
from collections import deque
from claude_agent_sdk import AgentHooks


class BoundedStateHooks(AgentHooks):
    """Maintain bounded state to prevent memory growth."""

    def __init__(self, max_history: int = 1000):
        #  UNBOUNDED (memory leak)
        # self._all_operations = []

        #  BOUNDED (fixed size)
        self._recent_operations = deque(maxlen=max_history)
        self._tool_counts = {}  # OK - bounded by number of tools

    async def on_post_tool_use(
        self, tool_name: str, tool_input: dict, tool_output: str
    ) -> str | None:
        """Track recent operations with bounded memory."""
        # Automatically evicts oldest when full
        self._recent_operations.append({"tool": tool_name, "timestamp": time.time()})

        # Update counts (bounded by tool types)
        self._tool_counts[tool_name] = self._tool_counts.get(tool_name, 0) + 1

        return None
```

### Cleanup Old State

Periodically clean up old state:

```python
import time
from claude_agent_sdk import AgentHooks


class CleanupHooks(AgentHooks):
    """Periodically clean up old state."""

    def __init__(self, max_age_seconds: int = 3600):
        self._operations: list[dict] = []
        self._max_age = max_age_seconds
        self._last_cleanup = time.time()

    async def on_post_tool_use(
        self, tool_name: str, tool_input: dict, tool_output: str
    ) -> str | None:
        """Track with periodic cleanup."""
        self._operations.append({"tool": tool_name, "timestamp": time.time()})

        # Cleanup every 100 operations
        if len(self._operations) % 100 == 0:
            self._cleanup_old_operations()

        return None

    def _cleanup_old_operations(self) -> None:
        """Remove operations older than max_age."""
        cutoff = time.time() - self._max_age
        self._operations = [op for op in self._operations if op["timestamp"] > cutoff]
```

## Fast Validation

### Early Returns

Return as soon as possible:

```python
from claude_agent_sdk import AgentHooks


class FastValidationHooks(AgentHooks):
    """Optimize validation with early returns."""

    async def on_pre_tool_use(self, tool_name: str, tool_input: dict) -> dict | None:
        """Fast validation with early returns."""
        # Quick checks first
        if tool_name not in ["Bash", "Edit"]:
            return None  # No validation needed

        # Only validate Bash/Edit
        if tool_name == "Bash":
            command = tool_input.get("command", "")

            # Fast length check
            if len(command) > 10_000:
                raise ValueError("Command too long")

            # Quick pattern check (compiled regex)
            if self._dangerous_pattern.search(command):
                raise ValueError("Dangerous command")

        return None

    # Compile regex once at init
    def __init__(self):
        import re

        self._dangerous_pattern = re.compile(
            r"rm\s+-rf\s+/|:(){ :|:& };:", re.IGNORECASE
        )
```

### Compiled Patterns

Pre-compile expensive operations:

```python
import re
from claude_agent_sdk import AgentHooks


class CompiledPatternHooks(AgentHooks):
    """Use compiled patterns for speed."""

    def __init__(self):
        #  SLOW: Compile every time
        # self.pattern_str = r'rm\s+-rf'

        #  FAST: Compile once
        self.dangerous_cmd = re.compile(r"rm\s+-rf\s+/", re.IGNORECASE)
        self.secret_api_key = re.compile(
            r'(api[_-]?key["\s:=]+)([^\s,}]+)', re.IGNORECASE
        )
        self.secret_token = re.compile(r'(token["\s:=]+)([^\s,}]+)', re.IGNORECASE)

    async def on_pre_tool_use(self, tool_name: str, tool_input: dict) -> dict | None:
        """Fast pattern matching with compiled regex."""
        if tool_name == "Bash":
            command = tool_input.get("command", "")

            # Fast: pattern already compiled
            if self.dangerous_cmd.search(command):
                raise ValueError("Dangerous command")

        return None
```

## Related Modules

See the Module References section in `SKILL.md` for the full module list and
what each one covers. The hub owns that index so the modules do not have to
keep parallel copies of it in sync.
