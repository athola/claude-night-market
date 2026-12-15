---
name: python-packaging
description: 'Packages Python for PyPI with uv: console entry points, publishing, and the requires-python floor. Use when releasing a package.'
globs: "**/*.py"
alwaysApply: false
category: packaging
tags:
- python
- packaging
- pyproject.toml
- uv
- pypi
tools: []
usage_patterns:
- package-creation
- pypi-publishing
- cli-tool-development
complexity: beginner
estimated_tokens: 550
---

# Python Packaging

## Overview

The general mechanics (`uv init`, `uv build`, `uv publish`, a `src/`
layout, `[project.scripts]` entry points) are standard and documented
by uv and the Python Packaging User Guide. This skill carries what
those sources do not: how this marketplace packages its own plugins,
and the check that a package runs on the oldest Python it claims.

## When To Use

- Adding or changing a `pyproject.toml`, in a plugin or a user project
- Lowering or raising `requires-python`
- Adding a console entry point or a dependency

## When NOT To Use

- Test layout and fixtures: use `Skill(parseltongue:python-testing)`
- Choosing whether a new dependency is safe to add: use
  `Skill(imbue:dependency-verification)` and
  `Skill(leyline:supply-chain-advisory)`

## Hold the requires-python Floor

`requires-python` is a promise, and nothing in a build checks it. A
package declaring `>=3.9` that uses `X | Y` at runtime, `match`, or
PEP 695 syntax installs on 3.9 and fails on first import. Check the
source against the floor:

```bash
uv run --project plugins/parseltongue parseltongue check-compat src --target-version 3.9
```

`--project` points uv at parseltongue's own environment, so the check
runs from any directory against any source tree. The path shown is
the plugin's place in a checkout. In an install that is not a
checkout, pass the installed plugin directory instead.

The report lists each file's `minimum_version` and the features that
set it. Any file above the declared floor is a defect: either lower
the syntax or raise `requires-python`. A file the running interpreter
cannot parse reports a `parse_floor` and an `error`. Its
`minimum_version` is then a lower bound, not a measurement, so rerun
the check under a newer interpreter before trusting it.

## Console Entry Points

A command users run after install is a `[project.scripts]` entry.
parseltongue's own is the working example:

```toml
[project.scripts]
parseltongue = "parseltongue.cli:main"
```

`main` returns an exit code instead of calling `sys.exit` itself, so
tests call it directly (`plugins/parseltongue/tests/test_cli.py`).

## Publishing

`uv build` writes the sdist and wheel to `dist/`, and `uv publish`
uploads them. In GitHub Actions, prefer PyPI trusted publishing over a
stored token, so the repository holds no long-lived credential. This
marketplace ships plugins through Claude Code, not PyPI, so none of its
plugins run this step.

## How This Marketplace Packages Plugins

The paths in this section exist in a checkout of the marketplace
repository.

- Each plugin is its own deployable with its own `pyproject.toml` and
  `uv.lock`, and must load with no other plugin installed. An import
  of another plugin, usually `leyline`, is optional: guard it with
  `try`/`except ImportError` and keep a working path without it
  (ADR-0001, `docs/adr/0001-plugin-dependency-isolation.md` in a
  checkout).
- Most plugins build with `hatchling`. A plugin with no
  `[build-system]` table runs from the checkout and is not installed.
- Plugin packages declare `requires-python = ">=3.9"` or higher, but
  hook import chains must run on 3.9 regardless, because hooks execute
  under the host system Python outside any virtual environment.
  `.github/workflows/python39-compat.yml` enforces that tier.
  `.claude/skills/night-market-build-and-env/SKILL.md` has the full
  tier table.
- Run a plugin's tools through its own environment:
  `cd plugins/<name> && uv run <command>`. Inside a git hook, wrap the
  call in `scripts/without-git-env.sh`, which strips the `GIT_*`
  variables a linked worktree would otherwise leak into it.

## Exit Criteria

- [ ] `parseltongue check-compat <src> --target-version <floor>`
  reports no file whose `minimum_version` exceeds the declared
  `requires-python` floor
- [ ] Any `parse_floor` in that report was rerun under an interpreter
  that parses the file
- [ ] `uv build` succeeds and `uv.lock` is committed beside the
  changed `pyproject.toml`
- [ ] Any import of another plugin is guarded and has a working path
  when that plugin is absent
