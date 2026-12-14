"""Capture from web tools other than Claude Code's WebFetch and WebSearch.

Every payload below is built from the formatter of a released server,
cited beside it, because an invented flat-list fixture once hid that no
WebSearch was ever stored (#1341). Claude Code types an MCP
``tool_response`` as a string, a list of content blocks or an object
(``McpOutput`` in ``@anthropic-ai/claude-agent-sdk`` sdk-tools.d.ts), and
no live payload was recorded, so each MCP case runs in all three forms.
"""

from __future__ import annotations

import json
import os
import re
import sys
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../hooks"))

import web_research_handler

HOOKS_JSON = Path(__file__).resolve().parents[2] / "hooks" / "hooks.json"
PAGE = "Body text of the page. " * 10  # past the 100-char floor


def _default_config() -> dict:
    return {
        "enabled": True,
        "feature_flags": {"lifecycle": True, "auto_capture": True},
        "safety": {"max_content_size_kb": 500},
    }


def _forms(*texts: str) -> list:
    """Return the same text blocks in each shape ``McpOutput`` allows."""
    blocks = [{"type": "text", "text": text} for text in texts]
    forms = [blocks, {"content": blocks}]
    if len(texts) == 1:
        forms.append(texts[0])
    return forms


@pytest.fixture
def run_hook(tmp_path, monkeypatch):
    """Run the hook; return stored files, graph entity ids and the context."""
    import shared.deduplication as dedup

    register = MagicMock()
    monkeypatch.setattr(dedup, "_get_index_path", lambda: tmp_path / "i.yaml")
    monkeypatch.setattr(dedup, "_index_cache", None)
    monkeypatch.setattr(dedup, "_index_mtime", 0)
    monkeypatch.setattr(web_research_handler, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(web_research_handler, "get_config", _default_config)
    monkeypatch.setattr(web_research_handler, "_try_register_graph_entity", register)

    def run(tool_name: str, tool_input: dict, tool_response) -> tuple:
        payload = {
            "tool_name": tool_name,
            "tool_input": tool_input,
            "tool_response": tool_response,
        }
        monkeypatch.setattr("sys.stdin", StringIO(json.dumps(payload)))
        out = StringIO()
        monkeypatch.setattr("sys.stdout", out)
        with pytest.raises(SystemExit):
            web_research_handler.main()
        stored = sorted(
            p.read_text(encoding="utf-8") for p in tmp_path.glob("staging/*.md")
        )
        ids = [c[1]["entity_id"] for c in register.call_args_list]
        printed = out.getvalue()
        context = (
            json.loads(printed)["hookSpecificOutput"]["additionalContext"]
            if printed
            else ""
        )
        return stored, ids, context

    return run


# -- Search payloads, one per server ------------------------------------------

# youdotcom-oss/agent-skills@c953aef packages/dsh-plugin/tests/fixtures/
# two-frame-sse.txt: content[0].text is the JSON of {"results": {"web": [...]}}.
YOU = json.dumps(
    {
        "results": {
            "web": [
                {
                    "url": "https://a.test/you",
                    "title": "You title",
                    "description": "You description",
                    "page_age": "2026-09-02T00:00:00",
                    "contents": {"highlights": ["You highlight"]},
                }
            ],
            "news": [],
            "knowledge": [],
        }
    }
)

# exa-mcp-server 3.5.1 dist/stdio.cjs, web_search_exa formatter.
EXA = "\n\n---\n\n".join(
    [
        "Title: Exa one\nURL: https://a.test/exa1\nPublished: 2026-01-02"
        "\nAuthor: N/A\nHighlights:\nfirst highlight\nsecond highlight",
        "Title: Exa two\nURL: https://a.test/exa2\nPublished: N/A"
        "\nAuthor: Someone\nText: exa body text",
    ]
)

# exa-mcp-server 3.5.1, web_search_advanced_exa: JSON.stringify(response).
EXA_ADVANCED = json.dumps(
    {
        "results": [
            {
                "url": "https://a.test/exaadv",
                "title": "Exa advanced",
                "highlights": ["adv highlight"],
            }
        ]
    }
)

# tavily-mcp 0.2.22 build/index.js formatResults.
TAVILY = (
    "Answer: a short answer\nDetailed Results:"
    "\n\nTitle: Tavily one\nURL: https://a.test/tav1\nContent: tav one content"
    "\nFavicon: https://a.test/favicon.ico"
    "\n\nTitle: Tavily two\nURL: https://a.test/tav2\nContent: tav two content"
)

# @brave/brave-search-mcp-server 2.2.0 dist/tools/web/index.js: an optional
# summarizer block, then one JSON.stringify(entry) block per result.
BRAVE = [
    "Summarizer key: abc123",
    json.dumps(
        {
            "url": "https://a.test/brave",
            "title": "Brave title",
            "description": "Brave description",
            "extra_snippets": ["extra"],
        }
    ),
]

# @perplexity-ai/mcp-server 1.5.0, perplexity_search formatter.
PERPLEXITY = (
    "Found 2 search results:\n\n"
    "1. **Perplexity one**\n   URL: https://a.test/ppl1\n   first snippet\n"
    "   Date: 2026-01-01\n\n"
    "2. **Perplexity two**\n   URL: https://a.test/ppl2\n   second snippet\n\n"
)

SEARCHES = [
    (
        "mcp__plugin_you_you__you-search",
        [YOU],
        {"https://a.test/you": ("You title", "You description")},
    ),
    (
        "mcp__exa__web_search_exa",
        [EXA],
        {
            "https://a.test/exa1": ("Exa one", "first highlight"),
            "https://a.test/exa2": ("Exa two", "exa body text"),
        },
    ),
    (
        "mcp__exa__web_search_advanced_exa",
        [EXA_ADVANCED],
        {"https://a.test/exaadv": ("Exa advanced", "adv highlight")},
    ),
    (
        "mcp__tavily-mcp__tavily_search",
        [TAVILY],
        {
            "https://a.test/tav1": ("Tavily one", "tav one content"),
            "https://a.test/tav2": ("Tavily two", "tav two content"),
        },
    ),
    (
        "mcp__brave-search__brave_web_search",
        BRAVE,
        {"https://a.test/brave": ("Brave title", "Brave description")},
    ),
    (
        "mcp__perplexity__perplexity_search",
        [PERPLEXITY],
        {
            "https://a.test/ppl1": ("Perplexity one", "first snippet"),
            "https://a.test/ppl2": ("Perplexity two", "second snippet"),
        },
    ),
]


@pytest.mark.parametrize(
    ("tool", "response", "hits"),
    [
        pytest.param(tool, form, hits, id=f"{tool.rsplit('__', 1)[1]}-{i}")
        for tool, texts, hits in SEARCHES
        for i, form in enumerate(_forms(*texts))
    ],
)
def test_an_mcp_search_is_stored_with_its_hits(run_hook, tool, response, hits) -> None:
    """GIVEN a search server's released output
    WHEN the hook runs on it
    THEN one capture holds every hit's URL, title and snippet
    """
    stored, ids, _ = run_hook(tool, {"query": "the query"}, response)

    assert len(stored) == 1
    for url, (title, snippet) in hits.items():
        assert url in stored[0]
        assert title in stored[0]
        assert snippet in stored[0]
    assert ids and ids[0].startswith("websearch_")


def test_an_mcp_search_keeps_the_shared_cap_of_ten_hits(run_hook) -> None:
    blocks = [
        json.dumps({"url": f"https://a.test/b{n}", "title": f"B{n}"}) for n in range(12)
    ]
    stored, _, _ = run_hook(
        "mcp__brave-search__brave_web_search", {"query": "q"}, _forms(*blocks)[0]
    )

    assert "https://a.test/b9" in stored[0]
    assert "https://a.test/b10" not in stored[0]


def test_an_mcp_search_snippet_is_screened(run_hook) -> None:
    """The safety checks WebFetch content gets apply to MCP hits too."""
    hit = json.dumps(
        {
            "url": "https://a.test/s",
            "title": "T",
            "description": "api_key = abcd1234efgh5678",
        }
    )
    stored, _, _ = run_hook(
        "mcp__brave__brave_web_search", {"query": "q"}, _forms(hit)[0]
    )

    assert "abcd1234efgh5678" not in stored[0]
    assert "https://a.test/s" in stored[0]


# -- Fetch payloads -----------------------------------------------------------

# mcp-server-fetch 2026.12.11 server.py: f"{prefix}Contents of {page_url}:\n{content}"
FETCH = f"Contents of https://a.test/page:\n# Page title\n\n{PAGE}"
FETCH_RAW = (
    "Content type application/json cannot be simplified to markdown, but here "
    f"is the raw content:\nContents of https://a.test/raw:\n{PAGE}"
)

# firecrawl-mcp 3.43.1 dist/index.js: text = JSON.stringify(document).
FIRECRAWL = json.dumps(
    {
        "markdown": f"# Firecrawl page\n\n{PAGE}",
        "metadata": {
            "title": "Firecrawl page",
            "sourceURL": "https://a.test/fc",
            "url": "https://a.test/fc",
            "statusCode": 200,
        },
    }
)

# tavily-mcp 0.2.22 formatResults on an extract response: no title or
# content, so both print as "undefined", and raw_content can span lines.
TAVILY_EXTRACT = (
    "Detailed Results:"
    f"\n\nTitle: undefined\nURL: https://a.test/tx1\nContent: undefined"
    f"\nRaw Content: first page\n{PAGE}"
    f"\n\nTitle: undefined\nURL: https://a.test/tx2\nContent: undefined"
    f"\nRaw Content: second page\n{PAGE}"
)

# exa-mcp-server 3.5.1 dist/stdio.cjs formatCrawlResults.
EXA_FETCH = (
    f"# Exa page one\nURL: https://a.test/ef1\nPublished: 2026-01-02\n\n"
    f"first exa page {PAGE}\n\n"
    f"# (no title)\nURL: https://a.test/ef2\n\nsecond exa page {PAGE}\n\n"
    "Error fetching https://a.test/ef3: CRAWL_NOT_FOUND"
)

FETCHES = [
    (
        "mcp__fetch__fetch",
        {"url": "https://a.test/page"},
        [FETCH],
        ["https://a.test/page"],
    ),
    (
        "mcp__fetch__fetch",
        {"url": "https://a.test/raw"},
        [FETCH_RAW],
        ["https://a.test/raw"],
    ),
    (
        "mcp__firecrawl__firecrawl_scrape",
        {"url": "a.test/fc"},
        [FIRECRAWL],
        ["https://a.test/fc"],
    ),
    (
        "mcp__tavily-mcp__tavily_extract",
        {"urls": ["https://a.test/tx1", "https://a.test/tx2"]},
        [TAVILY_EXTRACT],
        ["https://a.test/tx1", "https://a.test/tx2"],
    ),
    (
        "mcp__exa__web_fetch_exa",
        {"urls": ["https://a.test/ef1", "https://a.test/ef2", "https://a.test/ef3"]},
        [EXA_FETCH],
        ["https://a.test/ef1", "https://a.test/ef2"],
    ),
]


@pytest.mark.parametrize(
    ("tool", "tool_input", "response", "urls"),
    [
        pytest.param(tool, tool_input, form, urls, id=f"{tool.rsplit('__', 1)[1]}-{i}")
        for tool, tool_input, texts, urls in FETCHES
        for i, form in enumerate(_forms(*texts))
    ],
)
def test_an_mcp_fetch_stores_one_capture_per_page(
    run_hook, tool, tool_input, response, urls
) -> None:
    """GIVEN a fetch or scrape server's released output
    WHEN the hook runs on it
    THEN each page with content becomes its own capture and graph entity,
    and an error line is not stored as a page
    """
    stored, ids, _ = run_hook(tool, tool_input, response)

    assert len(stored) == len(urls)
    for url in urls:
        assert sum(url in text for text in stored) == 1
    assert len(ids) == len(urls)
    assert all("Error fetching" not in text for text in stored)


def test_a_multi_page_fetch_stores_at_most_five_pages(run_hook) -> None:
    """Each stored page can evict a capture from the 400-file queue."""
    pages = "\n\n".join(
        f"# Page {n}\nURL: https://a.test/p{n}\n\npage {n} {PAGE}" for n in range(7)
    )
    stored, _, _ = run_hook(
        "mcp__exa__web_fetch_exa", {"urls": []}, [{"type": "text", "text": pages}]
    )

    assert len(stored) == 5


def test_a_firecrawl_error_status_is_not_captured(run_hook) -> None:
    page = json.loads(FIRECRAWL)
    page["metadata"]["statusCode"] = 404
    stored, _, context = run_hook(
        "mcp__firecrawl__firecrawl_scrape",
        {"url": "https://a.test/fc"},
        _forms(json.dumps(page))[0],
    )

    assert stored == []
    assert "HTTP 404" in context


def test_a_fetch_continuation_is_not_captured(run_hook) -> None:
    """A start_index call returns a later slice of a page already captured."""
    stored, _, context = run_hook(
        "mcp__fetch__fetch",
        {"url": "https://a.test/page", "start_index": 5000},
        _forms(FETCH)[0],
    )

    assert (stored, context) == ([], "")


def test_a_fetch_segment_without_the_fetch_server_text_is_not_captured(
    run_hook,
) -> None:
    """A private server's own ``fetch`` tool must not reach the queue."""
    stored, _, context = run_hook(
        "mcp__internal-wiki__fetch",
        {"url": "https://wiki.internal/page"},
        _forms(f"Internal page body {PAGE}")[0],
    )

    assert (stored, context) == ([], "")


def test_a_non_http_url_is_not_captured(run_hook) -> None:
    stored, _, context = run_hook(
        "mcp__fetch__fetch",
        {"url": "file:///etc/hosts"},
        _forms(f"Contents of file:///etc/hosts:\n{PAGE}")[0],
    )

    assert (stored, context) == ([], "")


# -- What must not be captured ------------------------------------------------


@pytest.mark.parametrize(
    "tool",
    [
        "mcp__claude_ai_Gmail__search_threads",
        "mcp__claude_ai_Google_Drive__search_files",
        "mcp__plugin_github_github__search_code",
        "mcp__perplexity__perplexity_ask",
        "mcp__firecrawl__firecrawl_search",
        "mcp__tavily-mcp__tavily_crawl",
        "mcp__jina__read_url",
        "Fetch",
        "web_search",
        "brave_web_search",
    ],
)
def test_a_tool_off_the_allowlist_is_ignored(run_hook, tool) -> None:
    """A private search tool would write mail or files into the queue."""
    stored, ids, context = run_hook(tool, {"query": "q"}, _forms(*BRAVE)[0])

    assert (stored, ids, context) == ([], [], "")


@pytest.mark.parametrize(
    "payload",
    [
        {"tool_name": None, "tool_response": {}},
        {"tool_name": 3, "tool_response": {}},
        ["not", "an", "object"],
        {
            "tool_name": "mcp__fetch__fetch",
            "tool_input": ["https://example.com"],
            "tool_response": "Contents of https://example.com:\n" + PAGE,
        },
    ],
    ids=["null-name", "number-name", "array-payload", "array-input"],
)
def test_a_malformed_payload_exits_cleanly_and_stores_nothing(
    run_hook, tmp_path, monkeypatch, payload
) -> None:
    """The payload is outside input: a shape the hook cannot read is not a
    web-tool event. A null ``tool_name`` crashed the hook on ``startswith``.
    """
    monkeypatch.setattr("sys.stdin", StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit) as exited:
        web_research_handler.main()

    assert exited.value.code in (0, None)
    assert list(tmp_path.rglob("*.md")) == []


def test_an_allowlisted_tool_with_unparsable_output_stores_nothing(run_hook) -> None:
    stored, _, context = run_hook(
        "mcp__exa__web_search_exa",
        {"query": "q"},
        _forms("Rate limited, try again.")[0],
    )

    assert stored == []
    assert "Research detected via mcp__exa__web_search_exa" in context


def test_an_mcp_error_result_stores_nothing(run_hook) -> None:
    """A result flagged isError is not read, whatever its text holds."""
    response = {"content": _forms(BRAVE[1])[0], "isError": True}
    stored, _, _ = run_hook("mcp__brave__brave_web_search", {"query": "q"}, response)

    assert stored == []


# -- The matcher and main() agree --------------------------------------------


def _matcher() -> re.Pattern[str]:
    groups = json.loads(HOOKS_JSON.read_text())["hooks"]["PostToolUse"]
    (matcher,) = [g["matcher"] for g in groups if "WebFetch" in g["matcher"]]
    return re.compile(matcher)


@pytest.mark.parametrize(
    "tool",
    ["WebFetch", "WebSearch"]
    + [tool for tool, *_ in SEARCHES]
    + [tool for tool, *_ in FETCHES],
)
def test_the_matcher_fires_for_every_supported_tool(tool) -> None:
    assert _matcher().search(tool)


@pytest.mark.parametrize(
    "tool",
    [
        "mcp__claude_ai_Gmail__search_threads",
        "mcp__plugin_github_github__search_code",
        "mcp__x__fetch_issues",
        "mcp__x__web_search_exa_v2",
        "NotWebFetch",
    ],
)
def test_the_matcher_skips_lookalike_tools(tool) -> None:
    assert not _matcher().search(tool)
