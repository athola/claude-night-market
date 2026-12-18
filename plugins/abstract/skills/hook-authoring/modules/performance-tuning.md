# Hook Performance Tuning

Caching, profiling and performance tests for hooks that already meet the
budgets, plus a checklist and the slow patterns seen most often.

## Caching

### Expensive Computations

Cache expensive operations:

```python
from functools import lru_cache
from claude_agent_sdk import AgentHooks


class CachingHooks(AgentHooks):
    """Cache expensive computations."""

    @lru_cache(maxsize=128)
    def _is_safe_path(self, path: str) -> bool:
        """Cache path safety checks."""
        from pathlib import Path

        try:
            resolved = Path(path).resolve()
            # Expensive: file system operations
            return resolved.is_relative_to(Path.home())

        except (OSError, ValueError):
            return False

    async def on_pre_tool_use(self, tool_name: str, tool_input: dict) -> dict | None:
        """Use cached path validation."""
        if tool_name == "Read":
            file_path = tool_input.get("file_path", "")

            # Fast: cache hit on repeated paths
            if not self._is_safe_path(file_path):
                raise ValueError("Unsafe path")

        return None
```

### TTL Cache

Cache with time-to-live:

```python
import time
from typing import Any
from claude_agent_sdk import AgentHooks


class TTLCacheHooks(AgentHooks):
    """Cache with expiration."""

    def __init__(self, cache_ttl: float = 300.0):  # 5 minutes
        self._cache: dict[str, tuple[Any, float]] = {}
        self._cache_ttl = cache_ttl

    async def on_pre_tool_use(self, tool_name: str, tool_input: dict) -> dict | None:
        """Use TTL cache for config."""
        config = await self._get_config()  # Cached
        # Use config for validation...
        return None

    async def _get_config(self) -> dict:
        """Get config with TTL caching."""
        cache_key = "validation_config"
        now = time.time()

        # Check cache
        if cache_key in self._cache:
            value, expires = self._cache[cache_key]
            if now < expires:
                return value  # Cache hit

        # Cache miss: fetch and cache
        config = await self._fetch_config()  # Expensive
        self._cache[cache_key] = (config, now + self._cache_ttl)
        return config

    async def _fetch_config(self) -> dict:
        """Expensive config fetch."""
        # Simulate slow operation
        await asyncio.sleep(0.1)
        return {"max_command_length": 10000}
```

## Profiling Hooks

### Identify Bottlenecks

```python
import cProfile
import pstats
from io import StringIO
from claude_agent_sdk import AgentHooks


class ProfilingHooks(AgentHooks):
    """Profile hook performance."""

    def __init__(self, enable_profiling: bool = False):
        self.enable_profiling = enable_profiling
        self._profiler = cProfile.Profile() if enable_profiling else None

    async def on_pre_tool_use(self, tool_name: str, tool_input: dict) -> dict | None:
        """Profile validation."""
        if self.enable_profiling:
            self._profiler.enable()

        try:
            result = await self._validate(tool_input)
            return result

        finally:
            if self.enable_profiling:
                self._profiler.disable()

    async def on_stop(self, reason: str, result: Any) -> None:
        """Print profiling results."""
        if self.enable_profiling:
            s = StringIO()
            ps = pstats.Stats(self._profiler, stream=s)
            ps.sort_stats("cumulative")
            ps.print_stats(20)  # Top 20 functions
            print(s.getvalue())
```

## Performance Testing

### Benchmark Hooks

```python
import pytest
import time
from my_hooks import ValidationHooks


@pytest.mark.asyncio
async def test_validation_performance():
    """validate validation meets performance budget."""
    hooks = ValidationHooks()

    # Test 100 validations
    start = time.perf_counter()

    for _ in range(100):
        await hooks.on_pre_tool_use("Bash", {"command": "ls -la"})

    duration = time.perf_counter() - start
    avg_duration_ms = (duration / 100) * 1000

    # Assert meets target (< 100ms per validation)
    assert avg_duration_ms < 100, f"Validation too slow: {avg_duration_ms:.2f}ms"


@pytest.mark.asyncio
async def test_logging_performance():
    """validate logging doesn't block."""
    hooks = LoggingHooks()

    start = time.perf_counter()

    await hooks.on_post_tool_use("Bash", {"command": "ls"}, "output")

    duration_ms = (time.perf_counter() - start) * 1000

    # Logging should return quickly (< 500ms)
    assert duration_ms < 500, f"Logging too slow: {duration_ms:.2f}ms"
```

## Optimization Checklist

Before deploying hooks, verify:

- [ ] **Async I/O**: All I/O operations use async
- [ ] **Background Tasks**: Non-critical work runs in background
- [ ] **Batch Operations**: Multiple writes batched together
- [ ] **Bounded State**: No unbounded memory growth
- [ ] **Early Returns**: Fast paths return immediately
- [ ] **Compiled Patterns**: Regex patterns pre-compiled
- [ ] **Caching**: Expensive operations cached
- [ ] **Profiled**: Bottlenecks identified and optimized
- [ ] **Tested**: Performance tests verify budgets
- [ ] **Monitored**: Hook timing logged and tracked

## Common Performance Issues

### Issue 1: Blocking I/O

```python
#  SLOW: Blocking I/O
with open("log.txt", "a") as f:
    f.write(f"{tool_name}\n")

#  FAST: Async I/O
async with aiofiles.open("log.txt", "a") as f:
    await f.write(f"{tool_name}\n")
```

### Issue 2: Unbounded State

```python
#  MEMORY LEAK: Unbounded list
self._all_operations.append(operation)

#  BOUNDED: Fixed-size deque
self._recent_operations.append(operation)  # maxlen=1000
```

### Issue 3: Expensive Validation

```python
#  SLOW: Recompile every time
if re.search(r"dangerous", command):
    ...

#  FAST: Compiled once
if self._dangerous_pattern.search(command):
    ...
```

### Issue 4: Synchronous Network

```python
#  SLOW: Blocking HTTP
import requests

config = requests.get("http://api.example.com/config").json()

#  FAST: Async HTTP
import aiohttp

async with aiohttp.ClientSession() as session:
    async with session.get("http://api.example.com/config") as resp:
        config = await resp.json()
```

## Related Modules

See the Module References section in `SKILL.md` for the full module list and
what each one covers.
