# Skill Authoring Checklist

Quick-reference validation checklist for skill authors.

## Pre-Development

- [ ] Identified repeated task (done 5+ times, will do 10+ more)
- [ ] Confirmed no existing skill covers this
- [ ] Defined skill type (Technique, Pattern, or Reference)
- [ ] Chosen descriptive gerund-form name

## Frontmatter Validation

- [ ] `name`: ≤64 characters
- [ ] `name`: lowercase letters, numbers, hyphens only
- [ ] `name`: no reserved words (anthropic, claude)
- [ ] `description`: non-empty
- [ ] `description`: ≤1024 characters
- [ ] `description`: third person voice
- [ ] `description`: includes WHAT and WHEN

## Content Quality

- [ ] SKILL.md body under 500 lines
- [ ] Only context the agent doesn't already have
- [ ] Consistent terminology throughout
- [ ] No time-sensitive information
- [ ] Concrete examples, not abstract
- [ ] Clear distinction between skill types

## Structure

- [ ] File references one level deep
- [ ] No Table of Contents. A long file is split, not indexed
- [ ] Progressive disclosure pattern used
- [ ] Appropriate freedom level for task type

## TDD Compliance

- [ ] Created 3+ pressure scenarios
- [ ] Ran baseline without skill
- [ ] Documented baseline failures verbatim
- [ ] Tested with skill present
- [ ] Identified rationalizations
- [ ] Stated each boundary they crossed as a constraint with its reason

## Intent, Constraints, Exit Criteria

- [ ] States the intended outcome and why it matters
- [ ] Each constraint names what is behind it
- [ ] Listed specific exceptions
- [ ] Has an `## Exit Criteria` section with observable criteria
- [ ] No rationalization table or required declaration

## Scripts (if applicable)

- [ ] Scripts solve problems, don't punt to the agent
- [ ] Error handling is explicit
- [ ] No "voodoo constants"
- [ ] Required packages listed
- [ ] Clear execute vs read distinction
- [ ] MCP tools use fully qualified names

## Testing

- [ ] Tested on a small, fast model (with Claude models: Haiku)
- [ ] Tested on a mid-tier model (Sonnet)
- [ ] Tested on a large, frontier model (Opus)
- [ ] Tested real usage scenarios
- [ ] Team feedback incorporated

## Deployment

- [ ] Committed to git
- [ ] Pushed to fork
- [ ] Validated structure passes
- [ ] No narrative storytelling
- [ ] Supporting files justified

## Common Mistakes

Avoid these anti-patterns when authoring skills:

| Do NOT | Do Instead |
|--------|------------|
| Mix multiple concerns in one skill | Single responsibility per skill |
| Use vague language ("usually", "try to") | Explicit, mandatory language |
| Embed large code blocks inline | Reference external tools/scripts |
| Skip testing before deployment | Test with subagents across models |
| Keep core skill over 300 lines | Extract complexity to modules/tools |
| Skip trigger activation testing | Validate with `/skills-eval` |
