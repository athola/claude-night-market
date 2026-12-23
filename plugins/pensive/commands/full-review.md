---
name: full-review
description: Run a detailed review that picks its dimensions from what the codebase and diff contain.
---

# Unified Review Command

Run a detailed review using intelligent skill selection based on codebase analysis.

## Usage

```bash
# Auto-detect and run appropriate reviews
/full-review

# Focus on specific domains
/full-review api          # API surface review
/full-review architecture # Architecture review
/full-review bugs         # Bug hunting
/full-review tests        # Test suite review
/full-review rust         # Rust-specific review
/full-review math         # Mathematical review
/full-review makefile     # Makefile review (also /makefile-review)
/full-review shell        # Shell script review (also /shell-review)
/full-review safety-critical # NASA Power of 10 verifiable-code review
/full-review all          # Run all applicable
```

## Skill Detection

Automatically selects review skills based on:

1. **Language Detection**: File extensions and manifests
2. **File Patterns**: Makefiles, API definitions, test files
3. **Git Context**: Status and diffs
4. **Project Structure**: Architecture patterns and build systems

## Detection Matrix

| Pattern | Skills Triggered |
|---------|-----------------|
| `*.rs`, `Cargo.toml` | rust-review, bug-review, api-review |
| `openapi.yaml`, `routes/` | api-review, architecture-review |
| `test_*.py`, `*_test.go` | test-review, bug-review |
| `Makefile`, `*.mk` | makefile-review |
| Math algorithms | math-review, bug-review |
| ADRs, architecture docs | architecture-review |
| Low assertion density, unbounded loops, unproven recursion, fixed-bound violations | safety-critical-patterns |

## Execution Flow

1. **Context Analysis**: Analyze repository structure
2. **Skill Selection**: Choose based on detected patterns
3. **Parallel Dispatch**: Launch agents using the mapping below
4. **Integrated Report**: Consolidate findings

## Agent Dispatch Mapping

Skills are NOT agents. Use this table to dispatch correctly:

| Skill | Agent Type | Scope |
|---|---|---|
| bug-review | `pensive:code-reviewer` | Bugs, API, tests |
| api-review | `pensive:code-reviewer` | API focus |
| test-review | `pensive:code-reviewer` | Test focus |
| architecture-review | `pensive:architecture-reviewer` | ADR, design |
| rust-review | `pensive:rust-auditor` | Rust-specific |
| code-refinement | `pensive:code-refiner` | Quality |
| math-review | `general-purpose` | Invoke `Skill(pensive:math-review-playbook)` |
| makefile-review | `general-purpose` | Follow `Skill(pensive:unified-review-playbook)`'s `modules/makefile-review.md` |
| shell-review | `general-purpose` | Follow `Skill(pensive:unified-review-playbook)`'s `modules/shell-review.md` |
| safety-critical-patterns | `general-purpose` | Invoke `Skill(pensive:safety-critical-patterns)` |

When `pensive:code-reviewer` covers multiple domains,
dispatch once with combined scope rather than multiple
times with the same agent type.

## Output

- **Summary**: Overall assessment
- **Domain Findings**: Per-skill analysis
- **Integrated Issues**: Cross-domain patterns
- **Action Items**: Prioritized with owners

## Applying Findings

Only when the user asks for findings to be applied. Otherwise the review
ends at the report.

One context that applies every finding itself fills up, and one that
commits on a partial check gets its commits rejected. These hold:

- Write every finding to a ledger file in the scratchpad before the
  first edit. Mark each one applied, deferred, or skipped with a reason.
  The ledger survives a compaction.
- Take a baseline run of the root suite before the first edit.
- Group findings by plugin. Give each group to one implementer agent,
  with absolute paths and its part of the ledger. Groups that share files
  use `isolation: "worktree"` or run one after another. Ask the user to
  approve the roster before you dispatch four or more agents.
- Before each commit, run the touched plugin's format, lint, type check
  and tests. The commit hooks run all four.
- Before you report done, run the root suite again and compare it with
  the baseline. Commit hooks test only the plugins a commit changed.
