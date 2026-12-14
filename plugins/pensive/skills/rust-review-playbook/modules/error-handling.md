---
name: error-handling
description: Result/Option patterns, custom error types, and error propagation analysis
category: rust-review
tags: [errors, result, option, propagation]
---

# Error Handling

Analysis of error handling patterns and correctness in Rust code.

## Result and Option Usage

Evaluate:
- `Result` and `Option` usage patterns
- Custom error types design
- Context addition with `anyhow` or `thiserror`
- `?` propagation correctness

## Error Type Design

Check custom error types:
- Implements `std::error::Error`
- Provides meaningful context
- Conversion traits (`From`, `Into`)
- Error hierarchy structure

## Error Propagation

Best practices:
```rust
// Good: Proper error propagation
fn process() -> Result<(), ProcessError> {
    let data = fetch().context("failed to fetch")?;
    validate(&data)?;
    Ok(())
}
```

## Common Issues to Flag

- Panics in library code (`unwrap`, `expect`)
- Logging side-effects in error paths
- Mismatched error hierarchies
- Missing retry/backoff logic
- Silent error swallowing
- Over-generic error types

## Validate Before Side Effects

A function that changes state and then rejects its input returns an
error while the change stands. A caller that retries or gives up
leaves the half-applied state behind. Look for a guard that returns
`Err` after a flag is set, a row is written, or a message is sent.
Move the check before the first side effect, and a rejected call
changes nothing.

```rust
// Flag: the reservation is recorded even when the frame is rejected
fn reserve(&self, id: Id, frame_len: u64) -> Result<(), Error> {
    self.mark_reserved(id)?;
    if frame_len > MAX_FRAME_LEN {
        return Err(Error::FrameTooLarge { frame_len, max: MAX_FRAME_LEN });
    }
    // ...
}
```

A test for the fix asserts both halves: the call returns the error,
and the state it would have changed is unchanged.

## One Failure, One Variant

When two entry points reject the same input, they should return the
same error variant. A second variant for the same failure, or one that
exists only because the first has narrower field types, makes every
caller match both. Instead, widen the existing variant's fields (`u32`
to `u64`, say) and reuse it.

## Configured Durations

A `Duration` read from config reaches APIs that panic or overflow on
values a user can set. `tokio::time::interval` panics on a zero period,
and `Instant + d` panics on overflow for a very large `d`. Check both
ends where the config is parsed: refuse zero, and cap the upper bound.
Then name the bound in the error the operator sees.

## Error Context

Verify context is added:
- Operation context
- Input data context
- Failure reasons
- Recovery suggestions

## Output Section

```markdown
## Error Handling
### Issues Found
- [file:line] Panic in library: [details]
- [file:line] Missing context: [suggestion]

### Recommendations
- [error handling improvements]
```
