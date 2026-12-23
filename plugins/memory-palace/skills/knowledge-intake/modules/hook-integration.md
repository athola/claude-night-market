---
name: hook-integration
description: Memory-palace hooks that signal knowledge-intake candidates, with their deduplication index and safety checks
category: integration
tags: [hooks, url-detection, deduplication, safety]
dependencies: [knowledge-intake]
complexity: intermediate
estimated_tokens: 550
---

## Hook Integration

Memory-palace hooks detect content that may need knowledge intake
processing:

### Automatic Triggers

| Hook | Event | When Triggered |
|------|-------|----------------|
| `user_prompt` | UserPromptSubmit | User message contains URLs |
| `research_interceptor` | PreToolUse (same tools) | Before a search or fetch: checks local knowledge and shows any match. In `cache_only` mode it blocks every call, matched or not |
| `web_research_handler` | PostToolUse (WebFetch, WebSearch, MCP web tools below) | After a search or fetch |
| `local_doc_processor` | PostToolUse (Read) | Reading files in knowledge paths |
| `research_queue` | SessionEnd | Research sessions with 3+ web tool calls (WebSearch, WebFetch or an MCP tool below) |

### MCP Web Tools

`web_research_handler` also captures these MCP tools, matched by the
tool segment of `mcp__<server>__<tool>` whatever the server is named.
Each parser follows the released server's output, cited in
`tests/hooks/test_web_research_other_tools.py`. No live MCP payload has
been recorded. The hook reads all three forms Claude Code's types
allow: a string, a list of content blocks, or an object.
The formats come from the npm and PyPI packages. The hosted Exa and
Tavily endpoints were not checked against them.

| Kind | Tools |
|------|-------|
| Search | `you-search`, `web_search_exa`, `web_search_advanced_exa`, `tavily_search`, `brave_web_search`, `perplexity_search` |
| Fetch | `fetch` (only with the official server's `Contents of <url>:` line), `firecrawl_scrape`, `tavily_extract`, `web_fetch_exa` |

A search goes through the same safety screen and 10-hit cap as
WebSearch. A fetch stores one capture per page, at most 5 per call, and
skips a `fetch` call with a `start_index`.

Not captured, and why:

- `firecrawl_search`: its result items have no typed fields.
- `tavily_crawl`: it returns only 200-character previews.
- Jina `read_url`: it returns YAML, and the hook runs without PyYAML.
- `perplexity_ask`, `_research` and `_reason`: they return a written
  answer.
- A tool named like a search but off this list, such as a mail or drive
  search. Its private results must never reach the queue.
- Other harnesses: Cursor's fetch hook carries no page text, Codex fires
  no hook for `web_search`, and Gemini CLI, Qwen Code and OpenCode do not
  load this plugin's `hooks.json`.

### Hook Signals

When hooks detect potential knowledge content, they add context messages:

```
Memory Palace: New web content fetched from {url}.
Consider running knowledge-intake to evaluate and store if valuable.
```

```
Memory Palace: Reading local knowledge doc '{path}'.
This path is configured for knowledge tracking.
Consider running knowledge-intake if this contains valuable reference material.
```

### Deduplication

Hooks check the `memory-palace-index.yaml` to avoid redundant processing:
- **Known URLs**: "Content already indexed" - skip re-evaluation
- **Changed content**: "Content has changed" - suggest update
- **New content**: Full evaluation recommended

### Safety Checks

Before signaling intake, hooks validate content:
- Size limits (default 500KB)
- Secret detection (API keys, credentials)
- Data bomb prevention (repetition, unicode bombs)
- Prompt injection sanitization

### Index Schema Alignment

The deduplication index stores fields aligned with this skill's evaluation:

```yaml
entries:
  "https://example.com/article":
    content_hash: "xxh:abc123..."
    stored_at: "docs/knowledge-corpus/article.md"
    importance_score: 82           # From evaluation framework, in [0, 100]
    maturity: "growing"            # seedling, growing, evergreen
    routing_type: "both"           # local, meta, both
    last_updated: "2025-12-06T..."
```
