---
name: skill-authoring
description: 'Guide creating agent skills with TDD and persuasion principles. Use for new skill development.'
alwaysApply: false
category: skill-development
tags:
- authoring
- tdd
- skills
- writing
- best-practices
- validation
modules:
- modules/tdd-methodology.md
- modules/persuasion-principles.md
- modules/description-writing.md
- modules/progressive-disclosure.md
- modules/graphviz-conventions.md
- modules/deployment-checklist.md
- modules/advanced-patterns.md
- modules/authentication.md
- modules/error-handling.md
- modules/examples.md
- modules/testing-with-subagents.md
- modules/troubleshooting.md
- modules/validation.md
dependencies:
- modular-skills
- abstract:skill-graph-audit
estimated_tokens: 1500
---
# Skill Authoring Guide

## When NOT To Use

- Scoring a skill that already exists (use `abstract:skills-eval`)
- Authoring a hook (use `abstract:hook-authoring`)
- Verifying the skill fires (use `abstract:subagent-testing`)

## Overview

Writing effective agent skills requires Test-Driven Development (TDD) and
persuasion principles from compliance research. A skill is a SKILL.md file in
the open Agent Skills format, which several coding agents read (Claude Code,
Codex, Cursor and others). We treat skill writing as process documentation that
needs empirical validation rather than just theoretical instruction. Skills are
behavioral interventions designed to change model behavior in measurable ways.

By using TDD, we ensure skills address actual failure modes identified through testing. Optimized descriptions improve discovery, while a modular structure supports progressive disclosure to manage token usage. It states intent, constraints and exit criteria, and leaves the path between them to the session doing the work. `modules/persuasion-principles.md` carries the strength budget that decides which of the three each statement is.

### The Iron Law

**NO SKILL WITHOUT A FAILING TEST FIRST**

Every skill must begin with documented evidence of the agent failing without it.
This validates that you are solving a real problem. No implementation should
proceed without a failing test, and no completion claim should be accepted
without evidence. Detailed enforcement patterns for adversarial verification and
coverage gates are available in `imbue:proof-of-work`.

## Skill Types

We categorize skills into three types: **Technique** skills for specific methods, **Pattern** skills for recurring solutions, and **Reference** skills for quick lookups and checklists. This helps organize interventions into the most effective format for the task.

## Quick Start

### Skill Analysis
\`\`\`bash
# Analyze skill complexity
python scripts/skill_analyzer.py --file skills/<name>/SKILL.md

# Estimate tokens
python scripts/token_estimator.py --file skills/<name>/SKILL.md
\`\`\`

### Validation
\`\`\`bash
# Validate skill structure
python scripts/skill_validator.py --path skills/<name>/SKILL.md
\`\`\`

**Verification**: Run analysis and review token estimates before proceeding.
## Description Optimization

Skill descriptions must be optimized for semantic search and explicit triggering. Follow the formula `[What it does] + [When to use it] + [Key triggers]`. Use a third-person voice (e.g., "Guides...", "Provides...") and include specific, concrete use cases. Avoid marketing language or vague phrases like "helps with coding."

### Skill Character Budget (Claude Code 2.1.32+)

Agents cap how much skill description text they load. In Claude Code, the
description character budget **scales with context window** at 2% of available
context. This means:

| Context Window | Description Budget | Claude example |
|---------------|-------------------|----------------|
| 200K tokens | ~4,000 characters | Sonnet, Haiku |
| 1M tokens | ~20,000 characters | Opus 4.6 GA |

Previously constrained skills can use more descriptive text on larger windows. However, keep descriptions concise regardless: longer is not better. The scaling primarily prevents truncation for skills with legitimately complex trigger conditions, not as an invitation to add verbose content.

### Plugin Name Auto-Display (Claude Code 2.1.33+)

In Claude Code, plugin names are shown alongside skill descriptions in the `/skills` menu. Do not repeat the plugin name in skill descriptions: it is redundant and wastes character budget. Focus descriptions on what the skill does and when to use it.

## The TDD Cycle for Skills

### RED Phase: Document Baseline Failures
Establish empirical evidence that an intervention is needed. Create at least three pressure scenarios that combine time pressure and ambiguity. Run these in a fresh instance without the skill active and document the exact failures, such as skipped error handling or missing validation.

### GREEN Phase: Minimal Skill Implementation
Create the smallest intervention that addresses the documented failures. Write the `SKILL.md` with required frontmatter and content that directly counters the baseline failures. Include one example of correct behavior and verify that the same pressure scenarios now show measurable improvement.

### REFACTOR Phase: Sharpen the Triggers
Eliminate the ability for the agent to explain away requirements. Run pressure scenarios with the skill active to identify common rationalizations, such as claiming a task is "too simple" for the full process. Add explicit counters, such as exception tables and red flag lists, until rationalizations stop.

## Deciding Whether a Skill Applies

Skills must explicitly counter patterns where the agent attempts to bypass requirements. Common excuses include claiming a task is "too simple" or that a "spirit vs letter of the law" approach is sufficient. Skills should include red flag lists for self-checking, such as "Stop if you think: this is too simple for the full process." When exceptions are necessary, document them explicitly to prevent unauthorized shortcuts.

## Module References

For detailed implementation guidance:

**Core authoring cycle:**
- **TDD Methodology**: See `modules/tdd-methodology.md` for RED-GREEN-REFACTOR cycle details
- **Instruction Strength**: See `modules/persuasion-principles.md` for how hard to push, and what earns an invariant
- **Description Writing**: See `modules/description-writing.md` for discovery optimization
- **Progressive Disclosure**: See `modules/progressive-disclosure.md` for file structure patterns
- **Skill Selection**: See `../../shared-modules/skill-selection-judgment.md` for deciding whether a skill applies
- **Graphviz Conventions**: See `modules/graphviz-conventions.md` for process diagram standards

**Working with concrete skills (load when implementing or debugging):**
- **Annotated Examples**: See `modules/examples.md` for walk-throughs of well-authored skills in this repo
- **Advanced Patterns**: See `modules/advanced-patterns.md` for skill-to-skill coordination, conditional behavior, and scaling across activation contexts
- **Authentication**: See `modules/authentication.md` for skills that invoke `gh`, `glab`, MCP servers, or other authenticated tools
- **Error Handling**: See `modules/error-handling.md` for missing tools, timeouts, partial subagent results, and permission denials
- **Troubleshooting**: See `modules/troubleshooting.md` for diagnosing skills that do not behave as the test corpus says they should

**Validation and deployment (load when shipping):**
- **Validation**: See `modules/validation.md` for frontmatter parsing, reference resolution, and structural checks before merge
- **Testing with Subagents**: See `modules/testing-with-subagents.md` for running the Iron Law test in a fresh subagent (and `abstract:subagent-testing` for the broader pressure-testing methodology)
- **Deployment Checklist**: See `modules/deployment-checklist.md` for final validation before promoting a skill

## Deployment and Quality Gates

Before deploying, verify that the RED, GREEN, and REFACTOR phases are complete and documented. Frontmatter must be valid, descriptions optimized, and line counts kept under 500 lines. Ensure all module references are valid and at least one concrete example is included.

### Audience Fit

A SKILL.md hub is a `practitioner` document: its reader knows the
domain and is meeting this repository's take on it. Write the hub
for that reader, and put anything only a maintainer of the skill
would want into `modules/`, listed in the `modules:` frontmatter
so `progressive_loading` keeps it off the hub's token budget.
That is the same split the 500-line cap already forces, decided
by reader rather than by line count.

When the skill's reader is not a practitioner, say so in the
skill's opening line, and when the author has not decided, **ask,
do not guess**. Tier table, Socratic set, and extraction protocol:
`scribe:slop-detector` module `audience-targeting.md`.

### Scribe Validation
All markdown files must pass scribe validation. This includes a slop scan to ensure a score under 2.5 and doc verification to confirm all file paths and command examples work. Bullet-to-prose ratios must remain under 60% to maintain readability. Use `Skill(scribe:slop-detector)` and `Agent(scribe:doc-verifier)` for these checks.

## Integration and Best Practices

Individual skills are created using `skill-authoring`, while `modular-skills` handles the architecture of larger structures. `skills-eval` provides ongoing quality assessment. Avoid the common pitfall of writing skills based on theoretical behavior. Always use documented failures to guide development. Use progressive disclosure to prevent monolithic files and ensure that each intervention remains focused and token-efficient.
### Companion Skills

- `Skill(superpowers:writing-skills)`: the upstream superpowers take on
  authoring agent skills. Load it as a complementary reference for
  skill structure and craft alongside this guide's TDD cycle.

## Skill Directory Variable (Claude Code 2.1.69+)

In Claude Code, skills can reference their own directory using
`${CLAUDE_SKILL_DIR}` in SKILL.md content. This
variable resolves to the absolute path of the
directory containing the SKILL.md file. Use it for
referencing sibling files, data assets, or module
paths without hardcoding absolute paths:

```markdown
See `${CLAUDE_SKILL_DIR}/modules/advanced-patterns.md`
for detailed patterns.

Run: `python3 ${CLAUDE_SKILL_DIR}/scripts/check.py`
```

This is especially useful for skills that ship
alongside scripts or data files and need portable
path references that work regardless of where the
plugin is installed.

### Description Colon Fix (Claude Code 2.1.69+)

Skill descriptions containing colons (e.g.,
`description: "Triggers include: X, Y, Z"`) previously
failed to load from SKILL.md frontmatter. This is
fixed in 2.1.69. Skills without a `description:` field
also now appear in the available skills list (previously
they were silently excluded).

## Troubleshooting

### Common Issues

**Skill not loading**
Check YAML frontmatter syntax and required fields.
As of 2.1.69, skills without a `description:` field
still appear in the skills list, but descriptions
with colons must be quoted in YAML frontmatter.

**Token limits exceeded**
Use progressive disclosure - move details to modules

**Modules not found**
Verify module paths in SKILL.md are correct

## Exit Criteria

- [ ] The RED phase is documented with at least three pressure scenarios showing the agent failing
  without the skill, with exact failure descriptions recorded before implementation begins.
- [ ] The GREEN phase produces a SKILL.md with valid YAML frontmatter (quoted description,
  required `name` field) that loads without error in your coding agent.
- [ ] REFACTOR phase documents at least one discovered rationalization pattern and adds an
  explicit counter to the skill (exception table, red-flag list, or banned excuse list).
- [ ] `python scripts/skill_validator.py --path SKILL.md` exits 0 and SKILL.md is under 500 lines.
- [ ] The hub serves one declared reader tier, and material for a
  different one is in `modules/` and is listed in the frontmatter.
