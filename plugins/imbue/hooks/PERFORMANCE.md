# Scope-Guard Hook Performance Optimization

## Overview

The scope-guard UserPromptSubmit hook has been optimized to minimize latency on every user prompt while still providing real-time branch metrics monitoring.

## Performance Results

| Mode | Time | vs Original | Description |
|------|------|-------------|-------------|
| **Original** | 117ms | baseline | No optimizations |
| **Cold Cache** | 51ms | **2.3x faster** | First run after cache expires |
| **Warm Cache** | 12ms | **9.6x faster** | Subsequent runs within 60s TTL |
| **Disabled** | 2ms | **58x faster** | Completely bypassed |

**All modes pass the UserPromptSubmit target of <200ms.**

## Optimizations Applied

### 1. Caching System (60-second TTL)

Scope metrics don't change frequently during active development, so caching provides massive speedups:

The cache file is `${XDG_CACHE_HOME:-~/.cache}/imbue/scope-guard-cache-<hash>.txt`,
one per repository. A hit launches two programs: git to find the
repository root, and `date` to age the cache (bash 5 needs only git). The
hook then applies the per-session announce check and prints.

**Benefits** (measured 2026-12-14, Linux, this repository):
- First prompt: about 700ms (cache miss, git operations)
- Subsequent prompts within 60s: about 30ms (cache hit)

A miss with no uncommitted change reuses the branch diff, kept in
`scope-guard-diff-<hash>.txt` under the merge base and HEAD it was taken
from. That diff is most of a miss: a clean-tree miss took 0.21 s against
0.9 s on this repository (2026-12-20). A dirty tree, or a moved
merge base or HEAD, is diffed again.

The 51ms and 12ms figures elsewhere in this document predate the
announce check and the session lookup, and were measured on a smaller
repository.

**Configurable:**
```bash
export SCOPE_GUARD_CACHE_TTL=120  # Cache for 2 minutes instead
```

### 2. Faster Git Operations

Replaced slow git commands with optimized alternatives:

#### Before:
```bash
# Slow: runs git diff, then pipes through tail
stat_line=$(git diff "$base_branch" --stat 2>/dev/null | tail -1)
```

#### After:
```bash
# Fast: use --shortstat (single summary line)
stat_line=$(git diff "$base_branch" --shortstat 2>/dev/null)
```

**Savings:** ~10-20ms on large diffs

#### Before:
```bash
# Slow: nested git calls
merge_base_date=$(git log -1 --format=%ct "$(git merge-base "$base_branch" HEAD 2>/dev/null)" 2>/dev/null || echo "$(date +%s)")
```

#### After:
```bash
# Fast: separate merge-base call, reuse result
merge_base=$(git merge-base "$base_branch" HEAD 2>/dev/null)
if [ -n "$merge_base" ]; then
    merge_base_date=$(git log -1 --format=%ct "$merge_base" 2>/dev/null || echo "$(date +%s)")
else
    merge_base_date=$(date +%s)
fi
```

**Savings:** ~5-10ms (avoids re-running merge-base)

### 3. Fewer Program Launches

The launch count sets the hook's run time. On a Mac whose security
software checks every launch, starting any program costs about 0.25 s.
The hook uses bash builtins where they do the job, and one `git log` for
the commit count, HEAD and branch age. An uncached run launches at most 12
programs, down from 33.
`tests/unit/hooks/test_scope_guard_launch_budget.py` enforces both counts.

### 4. Disable Switch

For users who don't want scope-guard monitoring:

```bash
export SCOPE_GUARD_DISABLE=1
```

**Result:** 2.1ms execution time (immediate bypass, no git operations)

**Use cases:**
- Working on non-feature branches
- Quick prototyping sessions
- CI/CD environments where scope monitoring isn't needed

## Cache Behavior

### Cache Lifetime

The cache expires after 60 seconds (configurable via `SCOPE_GUARD_CACHE_TTL`):

```
Minute 0:00 - First prompt: 51ms (cache miss, git operations)
Minute 0:15 - Second prompt: 12ms (cache hit)
Minute 0:30 - Third prompt: 12ms (cache hit)
Minute 0:45 - Fourth prompt: 12ms (cache hit)
Minute 1:15 - Fifth prompt: 51ms (cache expired, refresh)
```

### Cache Invalidation

The cache automatically refreshes when:
1. **Time expires** (60 seconds default)
2. **Repository changes** (cache is per-repo based on path hash)
3. **Manual clear**: `rm ~/.cache/imbue/scope-guard-cache-*`

### Cache Location

- **Default:** `~/.cache/imbue/scope-guard-cache-{hash}.txt`
- **Custom XDG_CACHE_HOME:** `$XDG_CACHE_HOME/imbue/scope-guard-cache-{hash}.txt`

Each repository gets its own cache file based on the repository path hash.
The cache holds the measurement (per-metric levels and the message), never
whether a session was told, so a cache hit in one session does not silence
another.

### Announce Once Per Crossing

The hook prints its banner when a metric crosses a threshold it had not
crossed before in this session, or when the zone changes to yellow or red.
Prompts with the same levels get empty context. The levels last announced
are kept in `~/.cache/imbue/scope-guard-announced-{hash}.txt`, keyed by
session id and repository, and are rewritten whenever the levels change, so
dropping under a threshold and crossing it again announces again. A prompt
with no `session_id` is announced every time.

## Configuration Options

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SCOPE_GUARD_DISABLE` | `0` | Set to `1` to completely bypass scope-guard checks |
| `SCOPE_GUARD_CACHE_TTL` | `60` | Cache lifetime in seconds |
| `SCOPE_GUARD_BASE_BRANCH` | `main` | Base branch for comparison |
| `SCOPE_GUARD_GREEN_LINES` | `1000` | Most lines changed still green |
| `SCOPE_GUARD_YELLOW_LINES` | `1500` | Yellow starts above this instead, when set below GREEN |
| `SCOPE_GUARD_RED_LINES` | `2000` | Most lines changed before red |
| `SCOPE_GUARD_GREEN_FILES` | `8` | Most new files still green |
| `SCOPE_GUARD_YELLOW_FILES` | `12` | Yellow starts above this instead, when set below GREEN |
| `SCOPE_GUARD_RED_FILES` | `15` | Most new files before red |
| `SCOPE_GUARD_GREEN_COMMITS` | `15` | Most commits still green |
| `SCOPE_GUARD_YELLOW_COMMITS` | `25` | Yellow starts above this instead, when set below GREEN |
| `SCOPE_GUARD_RED_COMMITS` | `30` | Most commits before red |
| `SCOPE_GUARD_GREEN_DAYS` | `3` | Most days since the first commit still green |
| `SCOPE_GUARD_YELLOW_DAYS` | `7` | Yellow starts above this instead, when set below GREEN |
| `SCOPE_GUARD_RED_DAYS` | `7` | Most days since the first commit before red |

A value above the GREEN or the YELLOW bound is yellow, and above RED
is red. The prompt hook, the session-start hook and
`scripts/pre_pr_scope_check.sh` read these variables with these
defaults. The session-start hook skips the new-files rung.

### Example Configurations

**Fast development mode** (longer cache):
```bash
export SCOPE_GUARD_CACHE_TTL=300  # 5 minutes
```

**Strict monitoring** (shorter cache):
```bash
export SCOPE_GUARD_CACHE_TTL=30  # 30 seconds
```

**Disable for quick tasks**:
```bash
export SCOPE_GUARD_DISABLE=1
```

**Relaxed thresholds** (for larger projects):
```bash
export SCOPE_GUARD_RED_LINES=5000
export SCOPE_GUARD_GREEN_LINES=3000
export SCOPE_GUARD_RED_COMMITS=50
```

## Benchmarking

To re-benchmark the scope-guard hook:

```bash
python3 << 'EOF'
import subprocess
import time

hook = "plugins/imbue/hooks/user-prompt-submit.sh"

# Clear cache
import glob, os
for f in glob.glob(os.path.expanduser("~/.cache/imbue/scope-guard-cache-*")):
    os.remove(f)

# Benchmark cold cache
times = []
for i in range(3):
    start = time.perf_counter()
    subprocess.run(["bash", hook], capture_output=True, timeout=2, stdin=subprocess.DEVNULL)
    times.append((time.perf_counter() - start) * 1000)

print(f"Cold cache average: {sum(times)/len(times):.1f}ms")

# Benchmark warm cache
times = []
for i in range(3):
    start = time.perf_counter()
    subprocess.run(["bash", hook], capture_output=True, timeout=2, stdin=subprocess.DEVNULL)
    times.append((time.perf_counter() - start) * 1000)

print(f"Warm cache average: {sum(times)/len(times):.1f}ms")
EOF
```

Expected output:
```
Cold cache average: 51.4ms
Warm cache average: 12.2ms
```

## Performance Trade-offs

### Cache TTL Selection

**Shorter TTL (10-30s):**
- ✅ More up-to-date metrics
- ✅ Catches scope drift faster
- ❌ More git operations (slower)

**Longer TTL (60-300s):**
- ✅ Faster prompt responses
- ✅ Less git overhead
- ❌ Metrics may lag behind actual changes

**Recommendation:** 60s (default) balances freshness and performance for typical development workflows.

### Disabled Mode

**When to disable:**
- Working on documentation-only changes
- Quick experiments or spike work
- Non-git workflows
- CI/CD environments

**When to keep enabled:**
- Feature branch development
- Long-running work that needs scope monitoring
- Team environments with scope guidelines

## Related Documentation

- **Main Performance Guide:** `docs/performance/hooks.md`
- **Scope-Guard Skill:** `plugins/imbue/skills/scope-guard/SKILL.md`
- **Hook Types:** `plugins/abstract/skills/hook-authoring/modules/hook-types.md`

## Performance History

| Date | Version | Cold Cache | Warm Cache | Notes |
|------|---------|------------|------------|-------|
| 2025-01-06 | v1.0 | 117ms | - | Original implementation |
| 2025-01-06 | v2.0 | 51ms | 12ms | Added caching, optimized git commands |

**Total improvement:** 9.6x faster for typical usage (warm cache)
