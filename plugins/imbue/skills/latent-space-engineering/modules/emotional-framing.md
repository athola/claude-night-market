---
name: emotional-framing
description: Instruction tone for skills and agent prompts. Replace
  threats and encouragement alike with the intent, the constraint, and
  the reason behind it.
parent_skill: imbue:latent-space-engineering
category: methodology
estimated_tokens: 300
---

# Emotional Framing

## Principle

Tone is the wrong lever. Pressure language (threats, capitals, "last
chance") raises how often an instruction is followed, which helps only
where the instruction fits the situation and doubles the damage where it
does not. Encouragement ("you've got this") carries no information
either. What changes the output is what the delegate cannot know on its
own: the outcome wanted, the boundaries, and how the result will be
checked. This module applies the bounded-autonomy shape to a dispatch
prompt: intent, then constraints with their reasons, then exit criteria,
with firm wording kept for invariants.

## Anti-Patterns (Replace These)

| Threat Pattern | Problem |
|----------------|---------|
| "You MUST do X or the system will fail" | Buys compliance without saying what X protects, so a case where X is wrong gets X anyway |
| "CRITICAL: failure to comply will..." | Names a stake instead of the constraint, and the reader still has to guess the constraint |
| "WARNING: do NOT deviate from..." | Forecloses the deviation the situation may need, with no reason to weigh it against |
| "NEVER do X under ANY circumstances" | An absolute with no stated reason cannot be applied to a case the author did not foresee |
| "This is your LAST CHANCE to..." | Adds instruction load and no information |

## Preferred Patterns (Use These)

Each replacement says something the delegate could not derive. None of
them is reassurance.

| Pattern | What it carries |
|---------|-----------------|
| "The goal is Y. A good result looks like Z." | Intent and the destination |
| "Keep X unchanged, because callers depend on its output format." | A constraint with the reason behind it |
| "You may skip step N if the repo has no tests. Say so if you do." | A default with the stated way to deviate |
| "Done means: the suite passes and each finding cites a file and line." | Exit criteria anyone can check afterward |
| "The tests are in tests/unit and run with make test." | A local fact the delegate cannot find cheaply |

## Checklist for Skill Authors

1. Every sentence states intent, a constraint, an exit criterion, or a
   local fact. Cut the rest, encouragement included.
2. Count urgency markers. Each one guards an invariant: a trust
   boundary, a credential, a destructive command, or a safety-critical
   contract.
3. Each invariant names the failure behind it, ideally an incident in
   this repository.
4. The route between intent and exit criteria is left to the delegate
   unless a step is a machine contract (a hook exit code, a schema, an
   argv).

## When Urgency IS Appropriate

Firm, imperative wording belongs on the invariants that are
unrecoverable if wrong:

- Security boundaries (secret handling, auth)
- Data loss prevention (destructive operations)
- Constitutional rules (human approval requirements)

State these plainly and once, with the reason. The test: would violating
the instruction cause harm that cannot be undone? If yes, keep it firm
and say why. If no, it is a default or a fact, and it reads as one.
