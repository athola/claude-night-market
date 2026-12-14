---
name: synthesize
description: Merges, dedupes, ranks, and formats research findings into a report. Use after research agents return results from multiple channels to produce a ranked report.
alwaysApply: false
category: synthesis
tags:
  - merge
  - rank
  - format
  - report
estimated_tokens: 150
---
# Finding Synthesis

## When To Use

- After research agents return results from multiple channels
- Producing a final ranked report from raw findings

## When NOT To Use

- No research session is active (run `/tome:research-session` first)
- Refining a single channel (use `/tome:dig` instead)

Merge findings from all channels into a ranked report.

## Workflow

1. Merge: `tome.synthesis.merger.merge_findings()`
2. Rank: `tome.synthesis.ranker.rank_findings()`
3. Group: `tome.synthesis.ranker.group_by_channel()`
4. Format: `tome.output.report.format_report()`
5. Ground: after any hand edit of the formatted text, run
   `tome.output.citations.find_ungrounded_urls(text, findings)`.
   Remove each URL it returns, or find a source for it. A URL no
   finding carries was never retrieved.
6. Before the report leaves this skill as a post or an export, and when
   scribe is installed, run `Skill(scribe:slop-detector)` on it and fix
   what it reports.

## Output Formats

- **report**: Full sectioned markdown
- **brief**: Condensed 1-2 pages
- **transcript**: Raw session log

## Exit Criteria

- [ ] `merge_findings()`, `rank_findings()`, and `group_by_channel()`
      all called in sequence before output is formatted
- [ ] Output formatted via `format_report()` by default, or
      `format_brief()` / `format_transcript()` when the flag is set
- [ ] `find_ungrounded_urls()` returns an empty list for the final
      report text, or each URL it returns is removed or sourced
- [ ] Findings grouped by theme in the report, not presented as raw
      per-channel lists
- [ ] If the merged finding count is 0, this is stated explicitly
      rather than generating an empty or fabricated report
- [ ] If no active session exists, error emitted directing the user
      to run `/tome:research-session` first
