# Phase 4: Knowledge Queue Promotion Check

Check the memory-palace research queue for items needing
evaluation.

## Step 1: Scan Queue for Pending Items

Captures are written to the palace's data directory, not the checkout:

```bash
PALACE=$(ls -d ~/.claude/plugins/data/memory-palace-*/data 2>/dev/null | head -1)
ls -lt "$PALACE"/staging/*.md 2>/dev/null | head -20
ls -lt "$PALACE"/research-queue/*.yaml 2>/dev/null | head -20
```

`MEMORY_PALACE_DATA_DIR` relocates that directory when it is set.

Check for:

- `staging/webfetch-*.md` - Auto-captured web content
- `staging/websearch-*.md` - Auto-captured search results
- `research-queue/*.yaml` - One stub per research session, written at
  session end, with the session's `topic` in its frontmatter
- Any file whose frontmatter `status` is `pending_review` (the capture
  hooks write it quoted: `status: "pending_review"`)

`update_plugin_registrations.py` reads both directories and lists each
pending item as `capture` or `research-session`.

## Step 2: Report Queue Status

Display pending items using this format:

```markdown
## Knowledge Queue Status

### Pending Review (X items)
| File | Age | Topic | Priority |
|------|-----|-------|----------|
| webfetch-article-name-2026-01-15.md | 2 days | "Article Title" | medium |
| websearch-query-2026-01-10.md | 7 days | "Search Query" | medium |

### Action Required
- [ ] 3 items older than 7 days - review or archive
- [ ] 1 high-priority item awaiting decision
```

## Step 3: Prompt for Evaluation

For each pending item older than 3 days:

1. Display summary (topic, source, content preview)
2. Request decision:
   - Promote: mark it reviewed in place (Step 4)
   - Archive: move to `staging/archive/` with a rejection
     rationale
   - Defer: Keep in queue, optionally adjust priority
3. Execute decision (move file, update frontmatter)

Example evaluation prompt:

```
Queue Item: webfetch-claude-plugins-guide-2026-01-10.md (7 days old)
Topic: "Claude Code Plugin Development Guide"
Source: https://docs.anthropic.com/plugins/guide
Content: 2,340 chars

Decision options:
  [P]romote (mark reviewed)
  [A]rchive (not valuable)
  [D]efer (review later)
  [S]kip (next item)
```

## Step 4: Execute Promotions

For items marked for promotion:

Edit the capture's frontmatter in place, after a person has read it:

```yaml
status: processed        # was: pending_review
auto_generated: false    # was: true
```

Both edits are needed. The research interceptor serves a capture as
cached knowledge only when neither marks it unread, so this review is
what lets a capture reach a later session. `index promote --apply`
changes only the capture index, never these fields, and cannot replace
the review.

## Step 5: Track Decisions

Create TodoWrite items for each promotion decision:

```
queue-review:promoted:<filename>
queue-review:archived:<filename>
queue-review:deferred:<filename>
```

To skip queue check: use `--skip-queue` flag.
