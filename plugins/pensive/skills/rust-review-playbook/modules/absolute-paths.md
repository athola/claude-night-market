---
module: absolute-paths
category: rust-review
dependencies: [Read, Grep]
estimated_tokens: 450
tags: [imports, use-declarations, paths, style, clippy]
---

# Absolute Paths

An item reached through a long crate-rooted path in a function body
belongs in a `use` declaration at the head of the file. Readers look
for a module's dependencies in its `use` block. A path like
`crate::config::check_limits(..)` buried in a body hides one,
and repeating it costs width on every call.

This is a style finding. Report it as a nit, and defer to the
project's convention when it has one.

## What This Detects

The analyzer (`analyze_absolute_paths`) flags a path of three or more
segments rooted at `crate`, `std`, `core`, `alloc`, or a leading `::`,
in expression or type position:

```rust
// Flagged
let size = std::fs::metadata(&path)?.len();
crate::config::check_limits(size)?;
let seen: std::collections::HashSet<String> = HashSet::new();

// Preferred
use std::{collections::HashSet, fs};
use crate::config;

let size = fs::metadata(&path)?.len();
config::check_limits(size)?;
```

Importing the parent module and keeping one qualifier
(`fs::metadata`, `config::check_limits`) is a common choice
for free functions. It keeps the call site readable without a bare
name that could be confused with a local one. Either form clears the
finding.

Imports that only tests use go at the top of `mod tests`, not at the
head of the file. At the file head they warn as unused in a non-test
build.

## What It Leaves Alone

These match what clippy skips, checked against clippy 0.1.97:

- Two-segment paths (`crate::helper()`, `std::mem` as a module)
- Relative paths (`protocol::inner::deep()`), and `self::` or `super::`
  paths
- Macro calls (`tracing::error!`, `std::println!`), attributes, and
  derives
- `use` declarations, comments, and string literals
- `macro_rules!` bodies. The lint's docs exempt macro expansions,
  because a macro must spell paths absolutely (`::std::...`,
  `$crate::...`) to resolve at any call site. The `alloc` root
  follows the same docs and was not probed.

A deliberate qualification is fine too. `std::fmt::Result` written in
full beside `io::Result`, or a one-off path inside a `#[cfg]` block,
can be clearer than an import. Say so in the review rather than
flagging it.

## Limits

A regex cannot tell an external crate from a local module. The
detector does not flag `tokio::sync::mpsc::channel()`, which clippy
does lint. Check external-crate paths by eye, or run clippy.

## Confirming With Clippy

`clippy::absolute_paths` is in the opt-in `restriction` group. A
default `cargo clippy` run does not report it:

```bash
cargo clippy -- -W clippy::absolute_paths
```

Two `clippy.toml` keys tune it. `absolute-paths-max-segments`
(default 2) sets how many segments a path may have before it is
linted. `absolute-paths-allowed-crates` (default empty) exempts named
crates. A project that sets either has stated its convention: follow
it over this module's default.
