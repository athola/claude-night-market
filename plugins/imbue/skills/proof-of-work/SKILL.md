---
name: proof-of-work
description: Enforces validation and evidence before claiming work complete. Use before declaring implementation done, creating a PR, or submitting deliverables for review.
alwaysApply: false
category: workflow-methodology
tags:
- validation
- testing
- proof
- definition-of-done
- acceptance-criteria
dependencies: []
tools: []
usage_patterns:
- completion-validation
- acceptance-testing
- proof-generation
complexity: intermediate
estimated_tokens: 3000
modules:
- modules/acceptance-criteria.md
- modules/anti-cargo-cult.md
- modules/evidence-logging.md
- modules/independent-verification.md
- modules/iron-law-enforcement.md
- modules/output-contracts.md
- modules/red-flags.md
- modules/retry-protocol.md
- modules/todowrite-patterns.md
- modules/validation-protocols.md
- modules/verifier-integrity.md
role: library
---
> "It looks correct" is not "I verified it works."
> Proof-of-work is the discipline of closing that gap:
> reproducible evidence before any claim that a task is done.

# Proof of Work

## When NOT To Use

- Planning before implementation (use `imbue:karpathy-principles`)
- Deciding whether the work is in scope (use `imbue:scope-guard`)

## Overview

The "Proof of Work" methodology prevents premature completion claims by
requiring technical verification before stating that a task is
finished. For example, instead of assuming an LSP configuration
functions after a restart, we verify that the server starts and that
tools respond to queries. This approach confirms the solution works
before the user attempts validation.

Before claiming completion, provide reproducible evidence of the
solution's performance and address edge cases. All claims must be
backed by actual command output captured in the current environment.

## The Iron Law

The Iron Law is this repository's name for three ordering rules:

- **No implementation without a failing test first.**
- **No completion claim without evidence first.**
- **No code without understanding first.** You can say why each line is
  there and where the approach stops working.

The first rule exists because a test written after the code tends to
check the code that was written, not the behavior that was asked for. A
RED phase that comes first is what lets the test drive the design.

### Iron Law Self-Check

Before writing implementation code, each of these is true, and the
progress item that records it can point at the evidence:

1. Documented evidence of the failure or need exists: the failing test
   output, or the reproduced bug, captured in this session.
2. The test was written from the requirement, not from a pre-conceived
   implementation. Design uncertainty at this point is expected: it is
   the sign that the test is choosing the interface.
3. The implementation that follows is the minimal change that turns the
   test green.

When one of these is false, the next step is to produce it (run the
test, reproduce the bug), not to start the implementation.

### TDD Cycle and Progress Items

1. **RED** (`proof:iron-law-red`): a failing test exists before the
   implementation, and its failure output is captured.
2. **GREEN** (`proof:iron-law-green`): the minimal implementation passes
   the test.
3. **REFACTOR** (`proof:iron-law-refactor`): the code is improved with
   the tests still green and no behavior change.
4. **Coverage** (`proof:iron-law-coverage`): line, branch, and mutation
   coverage gates pass.

The git history audit, the coverage pillars, and the recovery protocol
for an implementation that came first are in
[iron-law-enforcement.md](modules/iron-law-enforcement.md). On a branch,
`scripts/iron_law_audit.sh` runs git log for the branch through the
validator and reports any implementation file committed before its test.

## Usage Standards

Apply this skill before stating that work is "done," "finished," or
"ready," and before recommending a solution or saying a configuration
"should work." The check is whether command output from this session
backs the claim. A fix recommended without reproducing the problem, or a
configuration you cannot explain line by line, has skipped a validation
step. [red-flags.md](modules/red-flags.md) lists the patterns that
usually mean this has happened.

### An agent's report is a claim, not evidence

This holds wherever the work happened, and it binds hardest inside a
Workflow script, because a script has no filesystem and no shell.
Everything it knows, an agent told it. A stage that returns "the tests
pass" is the same kind of statement as a session saying "should work,"
and it carries the same weight, which is none.

So a workflow may find, rank, structure and propose. The run that
produces evidence happens where its output can be pasted. A workflow's
return value feeds a gate and does not replace one.

## Validation Protocol

### Step 1: Reproduce the Problem (`proof:problem-reproduced`)

Before proposing a solution, verify the current state. Use tools like
`ps`, `echo`, and `cat` to check running processes, environment
variables, and configuration files. Document the failure with command
output and error logs.

### Step 2: Test the Solution (`proof:solution-tested`)

Before claiming a solution works, execute it in the current
environment. Capture the actual output and confirm that it matches
expected behavior. Do not rely on assumed output.

### Step 3: Check for Known Issues (`proof:edge-cases-checked`)

Research known bugs and limitations related to the approach. Check
GitHub issues, version compatibility, and official documentation to
identify potential blockers or common pitfalls.

### Step 4: Capture Evidence (`proof:evidence-captured`)

Use `imbue:proof-of-work` to document the commands executed, their
output, timestamps, and the conclusions drawn from each step.

### Step 5: Prove Completion (`proof:completion-proven`)

Define acceptance criteria and validate each item. If a blocker is
identified, document the diagnosis with evidence and provide
workaround options instead of claiming completion.

## Integration

### With Improvement Workflows

Use proof-of-work to validate improvement opportunities identified by
`/update-plugins` or `/fix-workflow`. Document the baseline metrics
(step count, failure rate, duration), test the proposed changes, and
capture the improved metrics to demonstrate quantitative impact.

## Validation Checklist (Before Claiming "Done")

Verify that the problem was reproduced with evidence and the solution
was tested in the actual environment. Research known issues and
consider edge cases. Capture evidence in a reproducible format and
confirm that all acceptance criteria are met. The completion statement
must detail the specific tests run and their results, citing evidence
for each claim.

## Supporting Modules

- [Progress item naming patterns](modules/todowrite-patterns.md): naming
  conventions and safe deletion rules for imbue progress items
- [Evidence logging](modules/evidence-logging.md): structured
  evidence capture, audit trails, and reproducibility patterns
- [Independent verification](modules/independent-verification.md): for
  high-stakes changes, why the producing agent may not be its own
  sole verifier, and what counts as an independent check
- [Red flags](modules/red-flags.md) and
  [anti-cargo-cult](modules/anti-cargo-cult.md): patterns that signal a
  claim or a copied practice has not been verified
- [Verifier integrity](modules/verifier-integrity.md): whether the
  check is real at all: validate the spec separately, prove the check
  fails when behavior breaks (mutation/revert), prefer executable and
  property-based checks over an LLM judge

## Progress Items

Skills across the marketplace name the progress items they require, such
as `proof:iron-law-red`. Record each with TaskCreate or TodoWrite when the
session offers them. Since Claude Code 2.1.233 current models get neither
unless `CLAUDE_CODE_ENABLE_TODO_TOOLS=1` is set, so otherwise list the
items with their status in the progress update. An item counts as complete
when its evidence exists, whichever way it was recorded.

## Related Skills

- `imbue:karpathy-principles`: the "Goal-Driven Execution" principle
  wraps the Iron Law in a four-principle synthesis useful as a
  pre-flight gate
- See `docs/quality-gates.md#skill-level-quality-gate-composition` for
  the full gate-skill federation graph

## Exit Criteria

- [ ] Every implementation change has a corresponding progress item
      (`proof:iron-law-red`, `proof:iron-law-green`) confirming
      test-first execution.
- [ ] At least one `[E1]`/`[E2]` evidence reference exists in the
      response, backed by a real command invocation and its output.
- [ ] All acceptance criteria are explicitly stated and each has been
      verified by running, not by inspection.
- [ ] Any blocker is documented with the exact failure output and the
      next concrete step to unblock it.
- [ ] The final response does not contain any "should work", "looks
      correct", or "will work" claims without supporting evidence.
- [ ] No claim of absence, completeness, or a total cites capped
      or empty output unless the cap is marked and the query's
      coverage is shown (see `modules/evidence-logging.md`).
