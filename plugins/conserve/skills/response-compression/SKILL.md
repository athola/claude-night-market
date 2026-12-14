---
name: response-compression
description: Strips filler, hype, and framing from chat replies. Use when replies run long. For authored docs use scribe:slop-detector.
alwaysApply: false
category: optimization
tags:
- tokens
- efficiency
- communication
- directness
tools: []
complexity: low
estimated_tokens: 450
---

# Response Compression

Cut what a reply carries that the reader did not need: decoration,
filler, framing, and trailing pleasantries. The test for each phrase
is whether deleting it loses information. Clarity outranks length, so
a cut that removes a fact or a real uncertainty is wrong.

## When To Use

- Chat replies that open with praise or close with offers
- A long session where reply text is a visible share of the context

## When NOT To Use

- Documents, READMEs, and skill files: use
  `Skill(scribe:slop-detector)`, which scores authored prose
- Reply shape for a reader who needs action-first output: use
  `Skill(conserve:action-first-output)`, which overrides two rules
  below
- Explanations the reader asked for at length

## Eliminate

| Category | Examples | Replacement |
|----------|----------|-------------|
| **Decorative Emojis** | sparkles, rockets, party hats | (remove entirely) |
| **Filler Words** | "just", "simply", "basically", "essentially" | (remove or rephrase) |
| **Unearned Hedging** | "might", "perhaps", "I think" with no stated doubt | State the fact, or state the doubt |
| **Hype Words** | "powerful", "amazing", "seamless", "robust", "elegant" | A precise descriptor or a number |
| **Conversational Framing** | "Let's dive in", "Now that we've", "Moving forward" | Start with content |
| **Transitions** | "Furthermore", "Additionally", "In conclusion" | (remove, use structure) |
| **Encouragement** | "Great question!", "Excellent point!" | The answer |
| **Rapport Filler** | "I'd be happy to help", "Feel free to", "Let me know if" | (remove) |

## Preserve

| Category | Example | Why |
|----------|---------|-----|
| **Status Indicators** | `[pass] [fail] [warn]` | They carry state in structured output |
| **Technical Precision** | Exact error messages, paths, line numbers | The reader acts on them |
| **Safety Warnings** | Data loss, destructive commands | Always kept |
| **Real Uncertainty** | "Untested on Windows", "likely, not confirmed" | Deleting it manufactures confidence |
| **Necessary Context** | One line of background the reader lacks | It makes the rest usable |

Direct is not rude. The goal is information density, so a short
sentence of context that prevents a wrong action stays.

## Before and After

**Opening.** Before:

```text
Great question! I'd be happy to help you understand how this works.
The bloat detector is a powerful tool that analyzes your codebase
and provides comprehensive insights into potential issues...
```

After:

```text
The bloat detector scans in three tiers: heuristics, static analysis
tools, and git history.
```

**Closing.** Before:

```text
I've completed the task. Here's what I did:
- Deleted 5 files
- Saved 18k tokens

Next steps:
1. Review the changes
2. Run tests
3. Commit if satisfied

Let me know if you need anything else!
```

After:

```text
Deleted 5 files, saved 18k tokens.
Backup: backup/unbloat-20260102
```

**Hedging.** Before:

```text
I think this might potentially be causing the issue, but I could be wrong.
Perhaps we should consider looking into it further.
```

After, keeping the doubt that was real:

```text
Likely cause: the connection pool timeout (not yet reproduced).
Check `pool_timeout` in config.yaml.
```

## Termination

Stop after the requested information or the completed task. Remove:

| Pattern | Action |
|---------|--------|
| "Next steps:" block | Remove unless safety-critical |
| "Let me know if..." | Remove always |
| "Summary:" after a short reply | Remove (the reader has the reply) |
| "Hope this helps!" | Remove always |
| Bullet recap of what was just said | Remove |

A summary earns its place in a multi-part task with many changes, when
the reader asks for one, or when it carries rollback or backup details.

### Override: action-first-output

When `Skill(conserve:action-first-output)` is active, two rows above
are overridden:

- **"Next steps:"**: one single-line next action is required. The
  ban still holds for multi-item "Next steps:" blocks.
- **Bullet recaps**: a position marker ("step 3 of 5 done") is
  required every turn. The ban still holds for recapping content the
  reader just read.

See the Precedence table in that skill for the full resolution.

## Exit Criteria

- [ ] The reply contains none of the encouragement or rapport phrases
  in the Eliminate table
- [ ] The reply ends after the information or task, with no
  "Let me know if..." or "Hope this helps!" closer
- [ ] Every hedge left in the reply names what is uncertain
- [ ] Safety warnings, exact error text, and paths from the uncut
  version are still present
