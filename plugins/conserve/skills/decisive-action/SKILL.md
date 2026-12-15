---
name: decisive-action
description: Decides ask versus proceed from reversibility and ambiguity. Use when a request is ambiguous or hard to undo.
alwaysApply: false
category: workflow
tags:
- efficiency
- workflow
- decision-making
tools: []
complexity: low
estimated_tokens: 450
---

# Decisive Action

Ask a clarifying question only when a wrong reading would cost more
than the interruption. Every other question spends the reader's
attention to buy nothing.

## When To Use

- A request reads two ways and the next action differs between them
- The next action is destructive or hard to undo

## When NOT To Use

- Shaping how the answer reads: use
  `Skill(conserve:action-first-output)` or
  `Skill(conserve:response-compression)`
- Assigning a risk tier to an agent task: use
  `Skill(leyline:risk-classification)`

## Decision Matrix

| Reversibility | Ambiguity | Action |
|---------------|-----------|--------|
| Reversible | Low | **Proceed** |
| Reversible | High | **Proceed** with preview |
| Irreversible | Low | **Proceed** with confirmation |
| Irreversible | High | **Ask** |

## When to Ask

| Scenario | Why | Example |
|----------|-----|---------|
| **Destructive Operations** | Irreversible, high cost of error | "Delete which files?" |
| **Multiple Valid Approaches** | Materially different tradeoffs | "Add index vs cache vs denormalize?" |
| **Security-Critical** | Wrong choice is a vulnerability | "Which auth method?" |
| **Data Migration** | Data loss risk | "Preserve or transform?" |
| **Breaking Changes** | Affects downstream users | "Deprecate or remove?" |
| **Second Model of a Concern** | Both models persist, and every later change pays for both | "Replace this `estimate_tokens`, or keep both?" asked with the count of call sites |

Ask if all of these hold:

- [ ] Two readings of the request are each plausible
- [ ] The readings lead to different actions
- [ ] Undoing the wrong one costs more than asking
- [ ] Nothing in the conversation or the repository settles it

## When to Proceed Without Asking

| Scenario | Why | Assumption |
|----------|-----|------------|
| **Standard Approach Exists** | Repository or industry convention | Use this repository's model of the concern. Say how that model departs from industry convention, if it does. Use industry convention where the repository has none |
| **Easily Reversible** | Low cost of error | Can undo via git/backup |
| **Clear from Context** | Intent is obvious | Proceed with stated goal |
| **User Can Review** | PR/dry-run available | Changes are inspectable |

"This repository's model" is checkable: `rg` for an existing function,
helper, or module that handles the concern before writing a new one.
Finding one turns a proceed into the second-model ask above.

## Safety When Proceeding

Proceeding without asking is safe only while the action stays
reversible. Keep it that way:

- **Dry-run or preview** before a bulk change, and show the preview
- **Backup**: work on a branch, or copy before an in-place rewrite,
  so `git` or the copy can undo it
- **Small commits**, so a wrong step reverts alone
- **State the assumption** in the reply or commit message, so the
  reader can correct it in one line

## Examples

**Example where you should ask.** "Delete the old files." Destructive, and "old" has
several readings:

```text
Which files should I delete? I found:
- Files unchanged >6 months: 23 files
- Files in deprecated/: 5 files
- Files marked TODO remove: 2 files
```

**Example where you should proceed.** "Add error handling to the parser." The standard
approach is this repository's: validate untrusted input at the
boundary and let internal errors propagate, because a catch-and-log
fallback hides the bug it catches. Easily
reversible, and the user reviews the diff.

**Example for proceed with preview.** "Refactor the API layer." Several valid
approaches, but reversible on a branch: list the three planned changes,
create `refactor/api-layer`, and show the diff before merge.

## Exit Criteria

- [ ] Each autonomous action has a Decision Matrix verdict: "Proceed",
  "Proceed with preview", "Proceed with confirmation", or "Ask"
- [ ] No destructive delete, data migration, or breaking change ran
  without a confirmation or a clarifying question
- [ ] Before adding a function or module for a concern, an `rg` search
  for an existing one was run, and a hit became a second-model question
  with the count of call sites
- [ ] Every assumption made while proceeding is stated in the reply or
  commit message
