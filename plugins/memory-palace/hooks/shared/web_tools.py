"""Read search hits and fetched pages from MCP web tools.

Each parser follows the output formatter of a released server. The
fixtures in ``tests/hooks/test_web_research_other_tools.py`` cite the
package and file. Tools are an allowlist keyed on the last segment of
``mcp__<server>__<tool>``, because the server segment depends on how the
user installed it. A broader match, such as any tool named ``search``,
would write mail or drive search results into the capture queue.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable

# Each stored page can evict an older capture from the queue. One
# batched fetch call keeps at most this many.
MAX_PAGES = 5

Hit = dict[str, str]
Page = dict[str, Any]


def mcp_texts(tool_response: Any) -> list[str]:
    """Return the text blocks of an MCP result.

    Claude Code types an MCP ``tool_response`` as a string, a list of
    content blocks or an object (``McpOutput`` in the Agent SDK). All
    three are read. Every supported server repeats its data as text,
    which leaves ``structuredContent`` unread.
    """
    if isinstance(tool_response, str):
        return [tool_response]
    if isinstance(tool_response, dict):
        if tool_response.get("isError"):
            return []
        tool_response = tool_response.get("content")
    if not isinstance(tool_response, list):
        return []
    return [
        block["text"]
        for block in tool_response
        if isinstance(block, dict)
        and block.get("type") == "text"
        and isinstance(block.get("text"), str)
    ]


def _is_http(url: Any) -> bool:
    return isinstance(url, str) and url.startswith(("http://", "https://"))


def _hit(url: Any, title: Any, snippet: Any) -> list[Hit]:
    if not _is_http(url):
        return []
    return [
        {
            "url": url,
            "title": title if isinstance(title, str) else "",
            "snippet": snippet if isinstance(snippet, str) else "",
        }
    ]


def _json(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return None


def _field(record: str, label: str) -> str:
    match = re.search(rf"^{label}: ?(.*)$", record, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _joined(values: Any) -> str:
    if isinstance(values, list):
        return " ".join(v for v in values if isinstance(v, str))
    return ""


# -- Search tools -------------------------------------------------------------


def _you_search(texts: list[str]) -> list[Hit]:
    hits: list[Hit] = []
    for text in texts:
        doc = _json(text)
        results = doc.get("results") if isinstance(doc, dict) else None
        web = results.get("web") if isinstance(results, dict) else None
        for item in web if isinstance(web, list) else []:
            if isinstance(item, dict):
                hits += _hit(
                    item.get("url"), item.get("title"), item.get("description")
                )
    return hits


def _exa_search(texts: list[str]) -> list[Hit]:
    hits: list[Hit] = []
    for text in texts:
        for record in text.split("\n\n---\n\n"):
            body = re.search(r"^(?:Highlights:\n|Text: )(.*)", record, re.M | re.S)
            hits += _hit(
                _field(record, "URL"),
                _field(record, "Title"),
                body.group(1).strip() if body else "",
            )
    return hits


def _exa_advanced_search(texts: list[str]) -> list[Hit]:
    hits: list[Hit] = []
    for text in texts:
        doc = _json(text)
        results = doc.get("results") if isinstance(doc, dict) else None
        for item in results if isinstance(results, list) else []:
            if isinstance(item, dict):
                snippet = _joined(item.get("highlights")) or item.get("text")
                hits += _hit(item.get("url"), item.get("title"), snippet)
    return hits


def _tavily_search(texts: list[str]) -> list[Hit]:
    hits: list[Hit] = []
    for text in texts:
        for record in re.split(r"\n\n(?=Title: )", text):
            hits += _hit(
                _field(record, "URL"),
                _field(record, "Title"),
                _field(record, "Content"),
            )
    return hits


def _brave_search(texts: list[str]) -> list[Hit]:
    hits: list[Hit] = []
    for text in texts:
        item = _json(text)
        if isinstance(item, dict):
            hits += _hit(item.get("url"), item.get("title"), item.get("description"))
    return hits


_PERPLEXITY_HIT = re.compile(
    r"^\d+\. \*\*(?P<title>.+?)\*\*\n   URL: (?P<url>\S+)\n"
    r"(?:   (?!Date: |Last updated: )(?P<snippet>.*)\n)?",
    re.MULTILINE,
)


def _perplexity_search(texts: list[str]) -> list[Hit]:
    return [
        hit
        for text in texts
        for m in _PERPLEXITY_HIT.finditer(text)
        for hit in _hit(m["url"], m["title"], m["snippet"])
    ]


SEARCH_PARSERS: dict[str, Callable[[list[str]], list[Hit]]] = {
    "you-search": _you_search,
    "web_search_exa": _exa_search,
    "web_search_advanced_exa": _exa_advanced_search,
    "tavily_search": _tavily_search,
    "brave_web_search": _brave_search,
    "perplexity_search": _perplexity_search,
}


# -- Fetch tools --------------------------------------------------------------


def _page(url: Any, content: str, status: Any = None) -> list[Page]:
    if not _is_http(url):
        return []
    return [{"url": url, "content": content.strip(), "status_code": status}]


_FETCH_HEADER = re.compile(r"^Contents of (\S+):\n", re.MULTILINE)


def _fetch(texts: list[str], tool_input: dict[str, Any]) -> list[Page]:
    # A start_index call returns a later slice of a page already captured.
    if tool_input.get("start_index"):
        return []
    pages: list[Page] = []
    for text in texts:
        # The header is what tells the official fetch server's output from
        # a private server's tool that is also named fetch.
        match = _FETCH_HEADER.search(text)
        if match:
            pages += _page(match.group(1), text[match.end() :])
    return pages


def _firecrawl_scrape(texts: list[str], tool_input: dict[str, Any]) -> list[Page]:
    pages: list[Page] = []
    for text in texts:
        doc = _json(text)
        if not isinstance(doc, dict) or not isinstance(doc.get("markdown"), str):
            continue
        meta = doc.get("metadata")
        if not isinstance(meta, dict):
            meta = {}
        url = meta.get("sourceURL") or meta.get("url")
        pages += _page(url, doc["markdown"], meta.get("statusCode"))
    return pages


def _tavily_extract(texts: list[str], tool_input: dict[str, Any]) -> list[Page]:
    pages: list[Page] = []
    for text in texts:
        for record in re.split(r"\n\n(?=Title: )", text):
            raw = re.search(
                r"^Raw Content: (.*?)(?:\nFavicon: .*)?\Z", record, re.M | re.S
            )
            if raw:
                pages += _page(_field(record, "URL"), raw.group(1))
    return pages


def _exa_fetch(texts: list[str], tool_input: dict[str, Any]) -> list[Page]:
    pages: list[Page] = []
    for text in texts:
        pages_text = re.sub(r"^Error fetching \S+: .*$", "", text, flags=re.MULTILINE)
        for record in re.split(r"\n\n(?=# .*\nURL: )", pages_text):
            parts = record.split("\n\n", 1)
            if len(parts) == 2:
                pages += _page(_field(parts[0], "URL"), parts[1])
    return pages


FETCH_PARSERS: dict[str, Callable[[list[str], dict[str, Any]], list[Page]]] = {
    "fetch": _fetch,
    "firecrawl_scrape": _firecrawl_scrape,
    "tavily_extract": _tavily_extract,
    "web_fetch_exa": _exa_fetch,
}


def tool_segment(tool_name: str) -> str | None:
    """Return the tool segment of an MCP tool name, None for any other name."""
    if not tool_name.startswith("mcp__"):
        return None
    return tool_name.rsplit("__", 1)[1]


def is_web_tool(tool_name: object) -> bool:
    """Tell a web tool from any other tool, a mail or drive search included."""
    if not isinstance(tool_name, str):
        return False
    segment = tool_segment(tool_name) or ""
    return (
        tool_name in ("WebFetch", "WebSearch")
        or segment in SEARCH_PARSERS
        or segment in FETCH_PARSERS
    )


def mcp_intent(tool_name: str, tool_input: dict[str, Any]) -> str:
    """Return the query or first URL of a supported MCP call, else ``""``.

    The search servers all name the field ``query``. ``fetch`` and
    ``firecrawl_scrape`` take ``url``, ``tavily_extract`` and
    ``web_fetch_exa`` take a ``urls`` list.
    """
    segment = tool_segment(tool_name) or ""
    if segment in SEARCH_PARSERS:
        return str(tool_input.get("query") or "")
    if segment in FETCH_PARSERS:
        urls = tool_input.get("urls")
        if isinstance(urls, list) and urls:
            return str(urls[0])
        return str(tool_input.get("url") or "")
    return ""


def search_hits(tool_name: str, tool_response: Any) -> list[Hit] | None:
    """Return the hits of a supported MCP search, None for any other tool."""
    parser = SEARCH_PARSERS.get(tool_segment(tool_name) or "")
    return None if parser is None else parser(mcp_texts(tool_response))


def fetched_pages(
    tool_name: str, tool_input: dict[str, Any], tool_response: Any
) -> list[Page] | None:
    """Return up to MAX_PAGES pages of a supported MCP fetch, None otherwise."""
    parser = FETCH_PARSERS.get(tool_segment(tool_name) or "")
    if parser is None:
        return None
    return parser(mcp_texts(tool_response), tool_input)[:MAX_PAGES]
