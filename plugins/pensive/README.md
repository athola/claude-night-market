# Pensive

Code review skills for Claude Code.
Specialized reviewers cover Rust, APIs, tests, blast radius,
and architecture.

## Installation

Install via the Claude Code plugin manager:
```bash
claude plugins install pensive
```

Or reference from the marketplace:
```json
{
  "plugins": ["pensive@claude-night-market"]
}
```

## Features

### Skills

| Skill | Description |
|-------|-------------|
| **unified-review-playbook** | Orchestrates reviews and selects appropriate domain-specific skills. |
| **api-review-playbook** | Evaluates public API surfaces and consistency. |
| **architecture-review-playbook** | Assesses architectural design and ADR compliance. |
| **bug-review-playbook** | Identifies logic errors and security vulnerabilities. |
| **rust-review-playbook** | Audits Rust code for ownership, safety, concurrency, and idiomatic type use (conversion, coercion, elision). |
| **test-review-playbook** | Evaluates test suite coverage and quality. |
| **math-review-playbook** | Reviews mathematical algorithms and numerical stability. |
| **fpf-review** | Functional/Practical/Foundation architecture review. |
| **code-refinement** | Analyzes living code for duplication, algorithmic inefficiency, clean code violations, and architectural misfit. |
| **blast-radius** | Analyzes code change blast radius with risk scoring, affected nodes, and untested functions. |
| **red-team-review-playbook** | Red-teams one change for surface area, security, bugs, and blast radius, with evidence-backed findings. |
| **safety-critical-patterns** | NASA Power of 10 rules adapted for verifiable code with context-appropriate rigor. |

### Commands

| Command | Description |
|---------|-------------|
| `/full-review` | Executes a unified review with automated skill selection. |
| `/api-review` | Audits API surface consistency. |
| `/architecture-review` | Evaluates design patterns and ADR alignment. |
| `/bug-review` | Scans for bugs and potential exploits. |
| `/rust-review` | Performs a safety audit for Rust projects. |
| `/test-review` | Analyzes test suite quality. |
| `/math-review` | Verifies mathematical correctness. |
| `/performance-review` | Detects time and space complexity hotspots via AST scan, with optional cross-language and call-chain analysis through gauntlet. |
| `/makefile-review` | Audits Makefiles against best practices. |
| `/red-team-review` | Red-teams a merge request, pull request, commit, or working tree before merge. |
| `/shell-review` | Checks shell script safety and portability. |
| `/fpf-review` | Executes an FPF architecture review. |
| `/refine-code` | Analyzes and improves living code quality across 6 dimensions. |
| `/skill-review` | Analyzes skill performance and stability. |
| `/skill-history` | Displays recent skill execution data with context. |

### Agents

| Agent | Description |
|-------|-------------|
| **code-reviewer** | General review agent with bug detection capabilities. |
| **architecture-reviewer** | Agent specialized in architectural assessment. |
| **rust-auditor** | Agent focused on Rust safety and security. |
| **blast-radius-reviewer** | Agent for graph-aware code review using blast radius analysis. |
| **code-refiner** | Agent for code quality refinement and refactoring plan generation. |

## Quick Start

### Unified Review

Run `/full-review` to automatically detect and execute relevant checks.
Focus on specific areas by appending the domain,
such as `/full-review api` or `/full-review bugs`.
Use `/full-review all` to execute all applicable domain reviews.

### Domain-Specific Reviews

Trigger specialized reviews directly for focused audits: `/rust-review`,
`/api-review`, `/test-review`, or `/fpf-review` for architectural analysis.

### Skill Performance Review

Use `/skill-review` to view health metrics across all skills.
Append `--unstable-only` to identify skills with a stability gap greater than
0.3. Use `/skill-history --last 1h` to view recent executions,
or filter by failures using `--failures-only`.
Both read the logs abstract's skill hooks write. An entry records the Skill
tool call that loads a skill. Its duration is load time, and its outcome
says whether the skill loaded.

## Skill Selection Logic

Unified reviews select skills based on codebase patterns.
Rust files (`*.rs`, `Cargo.toml`) trigger `rust-review`, `bug-review`,
and `api-review`. API definitions (`openapi.yaml`) trigger `api-review`
and `architecture-review`. Test files trigger `test-review`,
and build scripts trigger the `makefile-review` or `shell-review` module.

## Output Standards

Reviews produce structured output including an overall assessment,
high/medium/low severity findings with file and line references,
specific tasks with owners and dates, and a final recommendation to approve,
block, or approve with actions.

## Review Workflow

Reviews identify modified files and apply domain-specific checks.
Findings are documented with precise location data, severity rankings,
and specific remediation steps.

The `unified-review` workflow runs one reviewer per dimension and three
verifier lenses per finding. Its return lists a dimension whose reviewer
died under `missing` and one whose reviewer could not assess it under
`declined`, with the reason. Neither counts as reviewed. The lenses share
one model and their errors correlate. Reproduce a finding before acting
on it.

For platform clients that ship independently, the `parity-sweep`
workflow inventories each platform root and reports the features one
has and another lacks, each confirmed against the code on every
platform.

## Progress Tracking

Skills use `TodoWrite` for lifecycle tracking,
moving from surface inventory and exemplar research to consistency audits
and evidence logging.

## Session Forking (Claude Code 2.0.73+)

Fork sessions for parallel specialized reviews.
For example, use `claude --fork-session --session-id "security-audit"` to
isolate a security audit while maintaining the main review context.
Extract findings before closing the fork
and synthesize them into the final report.

## Skill Performance Monitoring

Pensive tracks skill execution to identify brittle tools by calculating the
stability gap: one minus the success rate of its worst 5-run window.
A gap below 0.2 means no window held a failure,
and a gap above 0.3 requires investigation.
Data is stored in `~/.claude/skills/logs/` in JSONL format,
with history aggregated in `.history.json`.

## Stewardship

Ways to leave this plugin better than you found it:

- Domain-specific review skills are an opportunity to
  add example findings so users know what good output
  looks like before running their first review
- The unified review selection logic could document its
  file-pattern matching rules in a reference table
- Output standards (severity levels, remediation steps)
  would benefit from a sample report for each domain
- Stability gap thresholds (0.2 stable, 0.3 investigate)
  could include guidance on how to recalibrate them

See [STEWARDSHIP.md](../../STEWARDSHIP.md) for the full
stewardship principles guiding this project.
