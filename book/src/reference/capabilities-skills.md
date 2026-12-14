# Skill Reference

Skills are methodology guides loaded via `Skill(plugin:skill-name)`.
They inject structured workflows, checklists,
and decision frameworks into the conversation.
Unlike commands, skills don't run a process;
they teach Claude Code *how* to approach a problem.

**See also**: [Capabilities Reference][cap-ref] |
[Commands][cap-cmd] | [Agents][cap-agents] |
[Hooks][cap-hooks] | [Workflows][cap-wf]

---

## Invocation Patterns

```bash
# Basic invocation
Skill(plugin:skill-name)

# With context
Skill(imbue:scope-guard) # When evaluating new features
Skill(imbue:proof-of-work) # Before claiming completion

# Chained invocation
Skill(superpowers:brainstorming)
# ... then later ...
Skill(imbue:scope-guard) # Evaluate brainstorm results
```

**Skill Components**: Every skill starts with YAML frontmatter (name,
description, tags, dependencies, token estimate).
Larger skills split content into a `modules/` directory.
Many skills define TodoWrite items as checkpoints
and exit criteria that mark the skill complete.
As of Claude Code 2.1.20+,
completed tasks can be deleted via TaskUpdate to reduce clutter, though
proof-of-work and audit items should be preserved.

**Skill Description Budget (2.1.32+)**:
Skill character budgets now scale at 2% of context window instead of a fixed
limit. On 200K context this yields ~4K chars, and on 1M context ~20K chars.
Skills from `--add-dir` directories are also auto-discovered (2.1.32+).
Skills without additional permissions
or hooks are auto-approved without user confirmation (2.1.19+).

---

## Abstract Plugin

### `abstract:skill-authoring`
TDD methodology for creating new skills.

**Invocation**: `Skill(abstract:skill-authoring)`

**TodoWrite Items**:
- `skill-authoring:test-scenario-defined`
- `skill-authoring:acceptance-criteria-written`
- `skill-authoring:skill-implemented`
- `skill-authoring:validation-passed`

**Usage Example**:
```bash
# When creating a new skill
Skill(abstract:skill-authoring)
# Follow TDD: write test scenario first
# Define acceptance criteria
# Implement skill to pass tests
# Validate with /abstract:test-skill
```

### `abstract:hook-authoring`
Security-first hook development patterns.

**Invocation**: `Skill(abstract:hook-authoring)`

The skill emphasizes input validation before any logic,
failing closed (deny by default), logging all actions for auditability,
and setting timeouts to prevent runaway hooks.

### `abstract:modular-skills`
Patterns for breaking large skills into modules.

**Invocation**: `Skill(abstract:modular-skills)`

Use this when a skill exceeds ~3000 tokens, covers multiple distinct concerns,
or has subcomponents that could be reused elsewhere.
The skill guides extracting pieces into a `modules/` directory.

### `abstract:escalation-governance`
Model escalation decision framework.

**Invocation**: `Skill(abstract:escalation-governance)`

**Decision Matrix**:
| Complexity | Model |
|------------|-------|
| Simple, obvious | haiku |
| Standard task | sonnet |
| Complex reasoning | opus |

### `leyline:progressive-loading`
The module-loading contract for skills with a `modules/` directory.

**Invocation**: `Skill(leyline:progressive-loading)`

Covers the frontmatter fields a hub declares, the validators that
check modules against disk, the hub and listing budgets, and
`MECWMonitor` checks before a module read. Authoring the split itself
is `abstract:modular-skills`.

### `leyline:sem-integration`
Foundation patterns for sem (semantic diff CLI) integration.

**Invocation**: `Skill(leyline:sem-integration)`

Provides detection, install-on-first-use, and output normalization
for integrating [sem](https://github.com/Ataraxy-Labs/sem)
entity-level diffs into git workflows. Consumers include
`imbue:diff-analysis`, `imbue:catchup`, `pensive:blast-radius`,
`sanctum:git-workspace-review`, and `sanctum:commit-messages`.

**Modules**: `detection` (CLI detection and install prompting),
`fallback` (output normalization for git diff fallback path).

---

## Imbue Plugin

### `imbue:scope-guard`
Anti-overengineering and scope control.

**Invocation**: `Skill(imbue:scope-guard)`

**Worthiness Formula**:
```
(BusinessValue + TimeCriticality + RiskReduction) / (Complexity + TokenCost + ScopeDrift)
```

**Thresholds**:
- `> 2.0` - Implement now
- `1.0 - 2.0` - Discuss first
- `< 1.0` - Defer to backlog

**TodoWrite Items**:
- `scope-guard:worthiness-scored`
- `scope-guard:backlog-compared`
- `scope-guard:budget-checked`
- `scope-guard:github-issue-created` (if deferring)
- `scope-guard:decision-documented`

**Workflow Example**:
```bash
# During brainstorming
Skill(imbue:scope-guard)
# Score proposed feature: (3 + 2 + 1) / (5 + 2 + 3) = 0.6
# Score < 1.0 -> Defer to backlog
# Create GitHub issue, add to backlog queue
```

### `imbue:proof-of-work`
Evidence-based completion validation.

**Invocation**: `Skill(imbue:proof-of-work)`

**The Iron Law**:
```
NO IMPLEMENTATION WITHOUT A FAILING TEST FIRST
NO COMPLETION CLAIM WITHOUT EVIDENCE FIRST
```

**TodoWrite Items**:
- `proof:problem-reproduced`
- `proof:solution-tested`
- `proof:edge-cases-checked`
- `proof:evidence-captured`
- `proof:completion-proven`
- `proof:iron-law-red` (TDD)
- `proof:iron-law-green` (TDD)
- `proof:iron-law-refactor` (TDD)

**Evidence constraint**: "looks correct", "should work" and "syntax
valid" are claims that need evidence. Run the code and capture its output,
because only a functional test shows the behavior the claim is about.

### `imbue:justify`
Post-implementation audit for AI additive bias.

**Invocation**: `Skill(imbue:justify-playbook)`

Scores changes on five signals: line ratio,
new files, test-logic tampering, new abstractions,
and workaround patterns. Checks Iron Law compliance
(tests must not be modified to match broken code)
and runs minimal-intervention analysis that weights
subtraction-first approaches.

**Bias Score Zones**:

| Score | Zone | Action |
|-------|------|--------|
| 0-0.5 | GREEN | Proceed |
| 0.5-1.5 | YELLOW | Justify each signal |
| 1.5-2.5 | RED | Rethink approach |
| 2.5+ | STOP | Likely wrong approach |

### `imbue:catchup`
Context recovery after session restart.

**Invocation**: `Skill(imbue:catchup-playbook)`

The skill walks through checking git status, reviewing open issues/PRs,
reading any session artifacts, and identifying work that was interrupted.
Useful after `/clear` or starting a new session on an in-progress branch.

### `imbue:review-core`
Scaffolding for detailed structured reviews.

**Invocation**: `Skill(imbue:review-core)`

Provides a framework: gather evidence-based findings, classify by severity,
and produce actionable recommendations.
Other review skills (pensive, sanctum) build on this foundation.

---

## Conserve Plugin

### `conserve:context-optimization`
MECW principles and 50% context rule.

**Invocation**: `Skill(conserve:context-optimization)`

**MECW Thresholds**:
- Target: 50% context utilization
- Warning: 70% utilization
- Critical: 85% utilization

Its `compression-strategies` module recommends one of clear and
catchup, a continuation agent, archive and summarize, or delegation
to a subagent. The `reversible-compression` and
`log-debugging-hygiene` modules cover large tool outputs and pasted
logs.

### `conserve:bloat-detector`
Detection algorithms for dead code and duplication.

**Invocation**: `Skill(conserve:bloat-detector)`

Detects dead code (0 references), stale files (6+ months unchanged),
God classes (500+ lines), and documentation duplication (85%+ similar content).
The `/bloat-scan` command uses this skill under the hood.

### `abstract:modular-skills` (includes optimization techniques)
Modular skill architecture patterns.

**Invocation**: `Skill(abstract:modular-skills)`

Covers four strategies: extracting content to modules, removing redundancy,
using progressive loading to defer rarely-needed sections,
and moving verbose documentation to separate files loaded on demand.
The `optimization-techniques` module provides skill size reduction
patterns.

### `conserve:code-quality-principles`
Core principles for AI-assisted code quality.

**Invocation**: `Skill(conserve:code-quality-principles)`

Establishes foundational principles for maintaining code quality when working
with AI assistance, including verification patterns
and anti-regression strategies.

### `conserve:decisive-action`
Decisive action patterns for efficient workflows.

**Invocation**: `Skill(conserve:decisive-action)`

Guides when to act decisively vs.
when to pause for confirmation,
reducing unnecessary back-and-forth while maintaining safety.

### `conserve:response-compression`
Response compression patterns.

**Invocation**: `Skill(conserve:response-compression)`

Techniques for reducing response verbosity without losing essential
information, optimizing token usage in conversations.

### `conserve:action-first-output`
Action-first output shaping for low-working-memory readers.

**Invocation**: `Skill(conserve:action-first-output)`

Shapes each turn so the first line is a runnable action: numbered
steps, position restated every turn, concrete time estimates, lists
capped at five. Sticky for the session until the reader says "stop
adhd mode". Ported from ayghri/i-have-adhd (MIT). Overrides
`response-compression` on trailing next actions and progress markers;
see the Precedence table in the skill.

---

## Sanctum Plugin

### `sanctum:git-workspace-review`
Repository state analysis.

**Invocation**: `Skill(sanctum:git-workspace-review)`

Examines staged changes, unstaged modifications, untracked files,
and branch status relative to remote.

### `sanctum:pr-prep`
PR preparation guidelines.

**Invocation**: `Skill(sanctum:pr-prep)`

**PR Template**: six dimensions in two registers. Who, Where, and
When are lookups and cost one table row each. Why and What-and-how are
arguments and get headings. See ADR-0021.

```markdown
| | |
|---|---|
| **Who** | audience; out-of-band reviewer if any |
| **Where** | internal blast radius; external consumers or `none` |
| **When** | when it lands; when it is fully integrated |

## Why
## What and how
## Test plan
## Checklist
```

### `sanctum:commit-messages`
Conventional commit formatting.

**Invocation**: `Skill(sanctum:commit-messages)`

**Format**:
```
<type>(<scope>): <subject>

<body>

<footer>
```

### `sanctum:do-issue`
GitHub issue resolution workflow.

**Invocation**: `Skill(sanctum:do-issue-playbook)`

Steps: fetch issue details, create branch, implement fix,
create PR linking issue.

---

## Pensive Plugin

### `pensive:bug-review`
Systematic bug hunting.

**Invocation**: `Skill(pensive:bug-review-playbook)`

Targets logic errors, null/undefined handling, resource leaks,
and race conditions. On a diff, five change lenses run when their
triggers match: state combinations, event order, nondeterministic
choice, contract collapse, and pinned dependency behavior.

### `pensive:api-review`
API surface evaluation.

**Invocation**: `Skill(pensive:api-review-playbook)`

Reviews naming consistency, error handling, versioning, and documentation.

### `pensive:test-review`
Test quality assessment.

**Invocation**: `Skill(pensive:test-review-playbook)`

Evaluates coverage, AAA pattern compliance, flaky test detection,
and edge case coverage.

### `pensive:architecture-review`
Architecture assessment.

**Invocation**: `Skill(pensive:architecture-review-playbook)`

Analyzes coupling/cohesion, dependency direction, layer violations,
and scalability concerns.

### `pensive:rust-review`
Rust-specific patterns.

**Invocation**: `Skill(pensive:rust-review-playbook)`

Focuses on unsafe code, lifetime management, memory safety,
and idiomatic patterns.
Includes 27 check modules spanning ownership and lifetimes,
error handling, concurrency (`concurrency-patterns`), unsafe
code and memory layout, dependency hygiene, and idiomatic-Rust
patterns.

---

## Memory Palace Plugin

### `memory-palace:knowledge-intake`
Knowledge curation and scoring.

**Invocation**: `Skill(memory-palace:knowledge-intake)`

**Scoring Criteria**:
| Criterion | Weight |
|-----------|--------|
| Novelty | 25% |
| Applicability | 25% |
| Durability | 20% |
| Connectivity | 15% |
| Authority | 15% |

### `memory-palace:knowledge-locator`
Spatial search patterns.

**Invocation**: `Skill(memory-palace:knowledge-locator)`

### `memory-palace:digital-garden-cultivator`
Garden maintenance patterns.

**Invocation**: `Skill(memory-palace:digital-garden-cultivator)`

**Maturity Levels**: seedling -> budding -> evergreen

---

## Parseltongue Plugin

### `parseltongue:python-async`
Async code review with parseltongue's analyzers.

**Invocation**: `Skill(parseltongue:python-async)`

Points at the `async_analysis` detectors for blocking calls, missing
awaits, timeouts, races, and unclosed sessions, plus the failure modes
they do not cover.

### `parseltongue:python-packaging`
Packaging with uv, and holding the `requires-python` floor.

**Invocation**: `Skill(parseltongue:python-packaging)`

Covers `parseltongue check-compat` against the declared floor and how
this marketplace packages its plugins.

### `parseltongue:python-performance`
Profiling and optimization.

**Invocation**: `Skill(parseltongue:python-performance)`

Tools covered: cProfile, line_profiler, memory_profiler.

---

## Scribe Plugin

### `scribe:slop-detector`
Detect AI-generated content markers.

**Invocation**: `Skill(scribe:slop-detector)`

**Detection Tiers**:
- Tier 1 (Highest Confidence): Words like "delve", "tapestry", "realm", "embark"
- Tier 2: Phrase patterns ("In today's fast-paced world",
  "cannot be overstated")
- Tier 3: Structural markers (em dash density, bullet ratio,
  sentence uniformity)

`scripts/slop_score.py --audit` also reads the comments of a Python,
Rust, Kotlin, TypeScript, JavaScript, Java, Go or Swift file named
directly.

### `scribe:style-learner`
Extract writing style from exemplar text.

**Invocation**: `Skill(scribe:style-learner)`

Creates style profiles that capture:
- Sentence length distribution
- Vocabulary preferences
- Structural patterns
- Voice and tone markers

### `scribe:doc-generator`
Generate and remediate documentation.

**Invocation**: `Skill(scribe:doc-generator)`

**Writing Principles**:
1. Ground every claim with specifics
2. Trim formulaic crutches
3. Show perspective with reasoning
4. Vary structure (mix prose and bullets)
5. Use active voice

---

## Hookify Plugin

### `hookify:writing-rules`
Guide for authoring behavioral rules.

**Invocation**: `Skill(hookify:writing-rules)`

Covers rule structure, pattern matching syntax, action types (block/warn/log),
and best practices for creating effective behavioral constraints.

### `hookify:rule-catalog`
Pre-built behavioral rule templates.

**Invocation**: `Skill(hookify:rule-catalog)`

Collection of ready-to-use rules for common scenarios:
- Git safety (no force push, no main commits)
- Security patterns (no secrets in code)
- Code quality (no TODO without issue)
- Workflow guards (no skip of quality gates)

---

## Spec-Kit Plugin

### `spec-kit:speckit-orchestrator`
Workflow coordination.

**Invocation**: `Skill(spec-kit:speckit-orchestrator)`

**Workflow**:
```
startup -> clarify -> specify -> plan -> tasks -> implement
```

### `spec-kit:task-planning`
Task generation patterns.

**Invocation**: `Skill(spec-kit:task-planning)`

Defines task attributes: ID, description, dependencies, and parallel marker [P].

---

**See also**: [Commands][cap-cmd] |
[Agents][cap-agents] | [Hooks][cap-hooks] |
[Workflows][cap-wf]

[cap-ref]: capabilities-reference.md
[cap-cmd]: capabilities-commands.md
[cap-cmd-ext]: capabilities-commands-extended.md
[cap-skills]: capabilities-skills.md
[cap-agents]: capabilities-agents.md
[cap-hooks]: capabilities-hooks.md
[cap-wf]: capabilities-workflows.md
