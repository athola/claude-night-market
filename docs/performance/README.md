# Performance

- **[Hook performance](hooks.md)**: the time and timeout of every hook, the
  targets, and how to keep a new hook fast. For maintainers.
- **[imbue hooks](../../plugins/imbue/hooks/PERFORMANCE.md)**: the scope
  guard's caching and its launch budget.
- **[sanctum hooks](../../plugins/sanctum/hooks/PERFORMANCE.md)**: how the
  Stop hooks stopped blocking.

Measure again with `python3 scripts/benchmark_hooks.py`.
