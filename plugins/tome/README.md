# Tome

Multi-source research plugin for Claude Code.

Tome runs autonomous research sessions across five
channels (code repositories, community discourse,
academic literature, the open web, and cross-domain
analogical reasoning via TRIZ), then synthesizes
findings into domain-appropriate reports.

## Commands

| Command | Purpose |
|---------|---------|
| `/tome:research-session "topic"` | Start a research session |
| `/tome:dig "subtopic"` | Refine results interactively |
| `/tome:cite` | Generate bibliography |
| `/tome:export` | Export for memory-palace |

## Research Channels

> **Overlap worth knowing.** Claude Code bundles `/deep-research`,
> which fans out over a similar channel set. Prefer it for a one-off
> question. Prefer tome when the result has to land in a session with
> domain weights, the TRIZ cross-domain channel, citations and the
> memory-palace export, which is what tome adds beyond the dispatch.
> `workflows/research.js` runs tome's own fan-out as a pipeline for
> callers who want that half alone. It only runs when asked for.


**Code archaeology**: GitHub implementations via API and
WebSearch. Extracts code patterns along with links.

**Community discourse**: Hacker News (Algolia API),
Lobsters, Reddit (JSON API), and tech blogs from curated
high-quality domains.

**Academic literature**: arXiv, Semantic Scholar, with an
open-access discovery chain (Unpaywall, CORE, PubMed
Central, OpenAlex). Routes PDFs through markitdown for the
agent to read, and provides fallback guidance for paywalled
content.

**Open web**: vendor documentation, standards, comparisons and news
through the You.com MCP server when configured and the built-in
WebSearch tool otherwise. Dispatched from medium depth, with a
positive control (RFC 2119) before its topic queries.

**TRIZ cross-domain**: Identifies adjacent fields where
analogous problems have been solved. Depth scales
dynamically from light (1 field) to maximum (5 fields
with full contradiction analysis).

Each channel has a card in `tome.channels.cards`: its kind
(retrieval or generative), the depth that enables it, whether it
runs a positive control, and its limitations. The planner gates on
the cards, and the research skill embeds one in every dispatch
prompt. `workflows/research.js` carries its own briefs and does not.
After each pass,
`tome.synthesis.verifier.verify_context` returns STOP or CONTINUE
from the query log, the controls and the frontier verdict, naming
which channels to rerun, reformulate or add. It allows two passes
by default. The design adapts OctoTools' tool cards and context
verifier (arXiv 2502.11271). ADR-0024 records what was taken and
what was left.

## Domain Classification

Topics are classified into domains that determine TRIZ
depth and channel weights:

| Domain | TRIZ Depth | Example Topic |
|--------|-----------|---------------|
| ui-ux | light | "react component patterns" |
| algorithm | medium | "async python patterns" |
| architecture | medium | "microservice communication" |
| data-structure | deep | "cache eviction policy" |
| scientific | deep | "monte carlo simulation" |
| financial | medium | "portfolio risk modeling" |
| devops | light | "kubernetes deployment" |
| security | medium | "TLS certificate rotation" |
| ai-agents | deep | "agent session memory" |
| methodology | deep | "TRIZ inventive principles" |

## Output Formats

- **report** (default): Full sectioned markdown
- **brief**: Condensed 1-2 pages
- **transcript**: Raw session log with bookmarks

## Skills

| Skill | Purpose |
|-------|---------|
| `research-playbook` | Pipeline orchestrator |
| `code-search` | GitHub search |
| `discourse` | Community scanning |
| `papers` | Academic literature |
| `triz` | Cross-domain analysis |
| `web-search` | Open-web search (You.com MCP or WebSearch) |
| `synthesize` | Merge and format |
| `dig-playbook` | Interactive refinement |

## Agents

| Agent | Channel |
|-------|---------|
| `code-searcher` | GitHub code search |
| `discourse-scanner` | HN, Lobsters, Reddit, blogs |
| `literature-reviewer` | arXiv, Semantic Scholar, PDFs |
| `web-searcher` | Open web via You.com MCP or WebSearch |
| `triz-analyst` | Cross-domain analogical reasoning |

## Integration

- **memory-palace** (optional): `/tome:export` writes the format
  memory-palace's knowledge-intake reads. tome does not need it
  installed.
- **scry**: Delegate complex visualizations
- **leyline**: Shared patterns and error handling

## Development

```bash
cd plugins/tome
uv sync --dev
uv run python -m pytest tests/ -v
```
