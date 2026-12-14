#!/usr/bin/env python3
"""Unified web research handler hook for PostToolUse web tools.

Handles WebFetch, WebSearch and the MCP search and fetch tools that
``shared.web_tools`` parses.

Combines web content processing, auto-capture to knowledge corpus queue,
and research storage prompting into a single PostToolUse hook.

Merges functionality from:
- web_content_processor.py: Safety checks, dedup, auto-capture storage
- research_storage_prompt.py: Lightweight storage reminder prompts

This hook captures research results when auto_capture is enabled (default: true).
When auto-capture is disabled or fails, it prompts the user to store findings.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from shared.config import get_config
from shared.deduplication import (
    SEARCH_KEY_PREFIX,
    _load_index,
    forget_stored,
    get_content_hash,
    get_stored_at,
    is_known,
    needs_update,
    update_index,
)
from shared.frontmatter import render_frontmatter
from shared.graph_entity import try_register_graph_entity
from shared.safety_checks import is_safe_content
from shared.text_utils import slugify
from shared.web_tools import fetched_pages, search_hits

if TYPE_CHECKING:
    from typing import Any

logger = logging.getLogger(__name__)

PLUGIN_ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# src/ on sys.path so memory_palace.* imports work in hook context
# ---------------------------------------------------------------------------
_SRC_DIR = str(PLUGIN_ROOT / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

# PLUGIN_ROOT is version scoped: hooks run from cache/<marketplace>/
# <plugin>/<version>/, so anything written under it is invisible to the
# next release. Captures are user data and outlive the version that
# wrote them, so they resolve through the persistent root instead
# (issue #661). DATA_ROOT equals PLUGIN_ROOT in a source checkout, which
# is what keeps tests reading their own fixtures.
from memory_palace.paths import persistent_root

DATA_ROOT = persistent_root(PLUGIN_ROOT)
STAGING_DIR = DATA_ROOT / "data" / "staging"
QUEUE_DIR = STAGING_DIR  # was docs/knowledge-corpus/queue before 1.5.0

# Unguarded, unlike the analytics import below: the title rules are core
# to what this hook stores, and the promoter shares them so a repaired
# title matches what capture would produce today (#624).
from memory_palace.corpus.titles import looks_like_title, title_from_url

try:
    from memory_palace.corpus.index_analytics import (
        _domain,
        _domain_authority,
        cluster_by_domain,
    )

    _ANALYTICS_AVAILABLE = True
except ImportError:  # pragma: no cover - src/ is not importable in every hook context
    _ANALYTICS_AVAILABLE = False


def _current_index() -> dict[str, Any]:
    """Return the live capture index for connectivity scoring.

    ``_load_index`` yields the empty sentinel on any read failure, so no
    guard is needed here: a missing index scores connectivity 0 rather
    than failing the capture.
    """
    return _load_index()


def _first_result_url(results: list[dict[str, str]]) -> str:
    """Best available URL for a search capture: the top hit's."""
    return results[0].get("url", "") if results else ""


def build_eval_table(url: str, index: dict[str, Any] | None) -> str:
    """Render the evaluation table from signals the index actually has.

    Emits only criteria that vary per capture and are derivable at fetch
    time: Authority from domain rank, Connectivity from topic-cluster
    size. Both reuse the helpers the promotion ranker scores on, so the
    table and the promote decision cannot drift apart.

    Novelty, Applicability, and Durability are deliberately omitted.
    None is computable here: the first two need a judgment about content,
    and durability is keyed on maturity tier, which is ``seedling`` for
    every capture, so it would print an identical number on every file.
    Previously all five read ``TBD`` on all 554 entries, implying a
    review that never ran (issue #649). A constant dressed as a
    measurement would be that same mistake in a new costume.
    """
    if not _ANALYTICS_AVAILABLE:
        return ""

    domain = _domain(url)
    authority = _domain_authority(domain)

    connectivity = 0.0
    detail = "no sibling captures yet"
    if index:
        sizes = {d: len(keys) for d, keys in cluster_by_domain(index).items()}
        if sizes:
            largest = max(sizes.values())
            mine = sizes.get(domain, 0)
            connectivity = mine / largest if largest else 0.0
            detail = f"{mine} of {largest} in largest cluster"

    return f"""## Evaluation Scores (Auto-Generated)

| Criterion | Score | Source |
|-----------|-------|--------|
| Authority | {authority:.2f} | domain rank ({domain}) |
| Connectivity | {connectivity:.2f} | {detail} |

Scored on structural signals only. Novelty and applicability need a
judgment call this hook cannot make; run knowledge-intake for those."""


def _try_register_graph_entity(
    palaces_dir: Path,
    entity_id: str,
    name: str,
    entity_type: str,
) -> None:
    """Register through the shared helper under this hook's label."""
    try_register_graph_entity(
        palaces_dir, entity_id, name, entity_type, source="web_research_handler"
    )


# The title shape rules are in the corpus package because the index
# promoter needs the same ruling to repair titles this hook stored
# before the rules were right (#624).
_looks_like_title = looks_like_title


def extract_title_from_content(content: str, url: str) -> str:
    """Extract a reasonable title from content or URL.

    Lines that read as model preamble rather than a page title are
    skipped, so a later real heading can still win. When no line
    qualifies, fall back to the URL slug (#621).
    """
    # Try to find a title-like line at the start
    lines = content.strip().split("\n")[:10]
    for raw_line in lines:
        line = raw_line.strip()
        # Skip empty lines and common prefixes
        if not line or (line.startswith("#") and len(line) < 5):
            continue
        # A heading is explicit markup, so it needs no length floor. A
        # plain line does, to avoid promoting stray one-word fragments.
        if line.startswith("#"):
            candidate = line.lstrip("#").strip()
        elif len(line) > 10:
            candidate = line
        else:
            continue
        if _looks_like_title(candidate):
            return candidate

    # Fall back to URL-based title
    return title_from_url(url)


def extract_content_from_webfetch(
    tool_response: dict[str, Any],
) -> tuple[str, str | None]:
    """Extract content and URL from WebFetch response."""
    content = ""
    url = None

    if isinstance(tool_response, str):
        content = tool_response
    elif isinstance(tool_response, dict):
        content = tool_response.get("content", "")
        url = tool_response.get("url")

        # Sometimes content is nested
        if not content and "result" in tool_response:
            result = tool_response["result"]
            if isinstance(result, str):
                content = result
            elif isinstance(result, dict):
                content = result.get("content", "")

    return content, url


# WebFetch reports transport failures as content text, e.g.
# "The server returned HTTP 429 Too Many Requests." Anchoring on this
# exact phrase keeps the detector precise: an article that merely
# mentions "404" or "HTTP 500" in prose is not a failed fetch.
_FETCH_STATUS_RE = re.compile(r"server returned HTTP\s+(\d{3})")


def detect_failed_fetch_status(
    tool_response: dict[str, Any] | str,
    content: str,
) -> int | None:
    """Return the HTTP status of a non-2xx fetch, or None if it looks OK.

    Storing an error body (HTTP 404/429/5xx page) as a seedling knowledge
    note pollutes the index (issue #547). The caller drops any response we
    can positively identify as non-2xx. A return of None means "no failure
    detected", not "verified 2xx": a present body without the failure
    signature is treated as a successful fetch, matching prior behavior.
    """
    if isinstance(tool_response, dict):
        for key in ("status_code", "status", "http_status"):
            val = tool_response.get(key)
            if isinstance(val, bool):
                continue
            if isinstance(val, int) and not 200 <= val < 300:
                return val
    match = _FETCH_STATUS_RE.search(content or "")
    if match:
        code = int(match.group(1))
        if 100 <= code < 600 and not 200 <= code < 300:
            return code
    return None


# WebFetch emits this exact notice when a URL bounces to a different
# host: what follows is the notice itself, not the page. Anchoring on
# the literal marker keeps this as precise as _FETCH_STATUS_RE.
_REDIRECT_NOTICE = "REDIRECT DETECTED"


def detect_null_capture(
    tool_response: dict[str, Any] | str,
    content: str,
) -> str | None:
    """Return why a 2xx response carried no content, or None if it did.

    Sibling of :func:`detect_failed_fetch_status`, which covers non-2xx
    responses. This covers fetches that succeeded but returned nothing
    usable: a redirect notice, or a structured result set with zero
    entries. Such captures were promoted on domain and cluster signals
    alone, scoring above much of the real corpus (issue #649).

    Only structural signals are used. The prose body is written by the
    model summarizing the page, so phrases like "no stories found" are
    not reliable: a capture can carry a full result table and still note
    that one subset is absent. Two heuristics built on that prose were
    tried against the live corpus and both deleted real research, which
    is why nothing here reads the summary text.
    """
    if _REDIRECT_NOTICE in (content or ""):
        return "redirect-notice"

    if isinstance(tool_response, dict):
        for key in ("results", "hits"):
            val = tool_response.get(key)
            if isinstance(val, list) and not val:
                return "empty-results"
        total = tool_response.get("nbHits")
        if isinstance(total, int) and not isinstance(total, bool) and total == 0:
            return "empty-results"

    return None


# WebFetch appends this when it saves a payload it could not decode.
# It is emitted by the tool, not written by the model, which puts it in
# the same class as _REDIRECT_NOTICE rather than in the class of prose.
_BINARY_MARKER_RE = re.compile(
    r"\[Binary content \(\s*([^,()]+?)\s*,\s*([\d.]+)\s*([KMG]?B)\s*\)",
    re.IGNORECASE,
)

_UNIT_BYTES = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}

# Below this share of the source, the response carries a note about the
# document rather than the document. The two captures in issue #661 sat
# at 0.3% and 0.5%; a PDF that genuinely converts lands two orders of
# magnitude above that, because text is a large fraction of a text PDF
# even after fonts and images are counted. The gap is wide enough that
# the exact cut does not have to be argued.
_CONVERTED_TEXT_RATIO = 0.02


def _binary_source_bytes(
    tool_response: dict[str, Any] | str,
    content: str,
) -> int | None:
    """Return the source size when the response says it was binary.

    Reads the tool's own marker first, then the declared MIME type and
    content length. Returns None when neither is present or the size
    cannot be parsed: an unmeasurable response is left alone, because
    the cost of a wrong rejection here is deleted research.
    """
    match = _BINARY_MARKER_RE.search(content or "")
    if match:
        size, unit = match.group(2), match.group(3).upper()
        try:
            return int(float(size) * _UNIT_BYTES[unit])
        except (ValueError, KeyError):
            return None

    if not isinstance(tool_response, dict):
        return None
    mime = tool_response.get("content_type") or tool_response.get("mime_type")
    if not isinstance(mime, str) or mime.startswith("text/"):
        return None
    length = tool_response.get("content_length")
    if isinstance(length, bool) or not isinstance(length, int):
        return None
    return length


def detect_unconverted_binary(
    tool_response: dict[str, Any] | str,
    content: str,
) -> str | None:
    """Return a reason when a binary payload never became text.

    Third sibling of :func:`detect_failed_fetch_status` and
    :func:`detect_null_capture`. Those cover non-2xx responses (#547)
    and 2xx responses carrying nothing (#649). This covers the 2xx
    response whose body is non-empty and is *about* the document rather
    than being it: WebFetch could not decode a PDF, so the model wrote a
    short note saying so and the note was stored as research (#661).

    Only structural signals are read, for the reason
    :func:`detect_null_capture` records: two heuristics built on the
    prose were tried against the live corpus and both deleted real
    research. Nothing here matches a sentence. The inputs are the
    marker the tool emits, the MIME type the response declares, and the
    length of the extracted text against the size of the source.

    A converted PDF trips the marker too, which is why size decides.
    """
    source_bytes = _binary_source_bytes(tool_response, content)
    if not source_bytes:
        return None
    if len(content or "") >= source_bytes * _CONVERTED_TEXT_RATIO:
        return None
    return "unconverted-binary"


def _websearch_hits(search_results: list[Any]) -> list[dict[str, Any]]:
    """Flatten WebSearch ``results`` into its hits.

    Claude Code sends one ``{"tool_use_id", "content": [hit, ...]}`` per
    search, mixed with strings of model commentary (``WebSearchOutput`` in
    ``@anthropic-ai/claude-agent-sdk``). A bare hit is accepted as well.
    """
    hits: list[dict[str, Any]] = []
    for item in search_results:
        if not isinstance(item, dict):
            continue
        if "url" in item or "content" not in item:
            hits.append(item)
        elif isinstance(item["content"], list):
            hits.extend(
                hit
                for hit in item["content"]
                if isinstance(hit, dict) and isinstance(hit.get("url"), str)
            )
    return hits


def extract_results_from_websearch(
    tool_response: dict[str, Any],
) -> list[dict[str, str]]:
    """Extract the first 10 search hits from a WebSearch response."""
    results = []

    if isinstance(tool_response, dict):
        search_results = tool_response.get("results", [])
        if isinstance(search_results, list):
            for hit in _websearch_hits(search_results)[:10]:
                results.append(
                    {
                        "url": hit.get("url", ""),
                        "title": hit.get("title", ""),
                        "snippet": hit.get("snippet", hit.get("description", "")),
                    },
                )

    return results


# The staging queue is written by a hook and drained by a person, so it
# grows without a ceiling unless one is stated. Measured on 2026-08-23:
# 2,544 files reaching back to March, none reviewed. Newest-first is the
# right order to keep, because a capture's value decays: this week's
# fetch may still be acted on, a March one will not.
QUEUE_KEEP = 400

# Below this the backlog is not worth mentioning. It must sit under
# QUEUE_KEEP: prune_queue holds the backlog at QUEUE_KEEP, and a
# threshold of 500 over a keep of 400 meant the notice could never fire
# while 400 of 400 captures sat pending_review and were pruned unread.
QUEUE_NOTICE_THRESHOLD = QUEUE_KEEP // 2

# The session this hook call belongs to, read from the payload. Empty
# when a caller (a test, a script) supplies none.
_SESSION: dict[str, str] = {"id": ""}

# Session markers older than this are removed when a new one is written.
_NOTICE_MARKER_TTL_SECONDS = 7 * 24 * 3600


def capture_notice_due(session_id: str) -> bool:
    """Say whether this session has yet to hear about a capture.

    The capture notice was printed after every fetch: 389 notices, 70K
    characters, carrying nothing the session acted on. A session now
    hears it once, with the backlog count when there is one. Without a
    session id there is no way to tell calls apart, so it is always due.
    """
    token = re.sub(r"[^A-Za-z0-9_-]", "", session_id)[:64]
    if not token:
        return True
    markers = DATA_ROOT / "data" / "state" / "capture-notice"
    marker = markers / token
    if marker.exists():
        return False
    try:
        markers.mkdir(parents=True, exist_ok=True)
        cutoff = time.time() - _NOTICE_MARKER_TTL_SECONDS
        for old in markers.iterdir():
            if old.stat().st_mtime < cutoff:
                old.unlink()
        marker.touch()
    except OSError as exc:
        logger.warning("web_research_handler: notice marker not written: %s", exc)
    return True


def prune_queue(directory: Path, keep: int = QUEUE_KEEP) -> int:
    """Drop the oldest auto-captures beyond ``keep``, and report how many.

    Only files carrying the ``webfetch-`` or ``websearch-`` prefix are
    eligible. That prefix is the line between what this hook wrote
    unattended and what
    a person named and filed: the curated entries in this directory are
    tracked in git and carry no prefix, and deleting those to tidy a
    machine's leavings would be the wrong trade.

    Never raises. Pruning runs after a capture succeeds, so it must not
    become the reason a capture is reported as failed.
    """
    try:
        captures = sorted(
            [*directory.glob("webfetch-*.md"), *directory.glob("websearch-*.md")],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
    except OSError:
        return 0

    removed: set[str] = set()
    for stale in captures[keep:]:
        try:
            stale.unlink()
        except OSError:
            continue
        removed.add(_stored_at(stale))
    try:
        forget_stored(removed)
    except (OSError, TimeoutError) as exc:
        logger.warning("web_research_handler: index not pruned: %s", exc)
    return len(removed)


def _stored_at(capture: Path) -> str:
    """Return the ``stored_at`` an index entry records for ``capture``."""
    try:
        return str(capture.relative_to(DATA_ROOT))
    except ValueError:
        return str(capture)


def queue_backlog(directory: Path) -> int:
    """Count the auto-captures waiting review, the files prune_queue manages."""
    return len(list(directory.glob("webfetch-*.md"))) + len(
        list(directory.glob("websearch-*.md"))
    )


def capture_notice(url: str, filename: str, length: int, backlog: int) -> str:
    """Report a capture, and mention the backlog only when it is one.

    The previous notice ended every capture with "IMPORTANT: Do NOT
    delete without evaluation - run knowledge-intake to review". It
    fired on every fetch for five months and was acted on none of those
    times. An instruction repeated that often without being met stops
    reading as an instruction, and teaches a reader to skim the whole
    channel it arrives on.
    """
    lines = [
        f"Memory Palace: captured {url}",
        f"  stored as {filename}, {length:,} chars",
    ]
    if backlog >= QUEUE_NOTICE_THRESHOLD:
        lines.append(
            f"  {backlog} captures are waiting review;"
            " Skill(memory-palace:palace-index-curator) drains them"
        )
    return "\n".join(lines)


def _session_capture_notice(url: str, filename: str, length: int) -> list[str]:
    """Return the capture notice when this session has not had one yet."""
    if not capture_notice_due(_SESSION["id"]):
        return []
    return [capture_notice(url, filename, length, queue_backlog(QUEUE_DIR))]


def _store_to_queue(  # noqa: PLR0913 - one queue entry carries this many fields
    filename: str,
    content: str,
    content_hash: str,
    source_ref: str,
    title: str,
    *,
    null_capture: str | None = None,
) -> str | None:
    """Write a queue entry file and update the dedup index.

    Returns the stored path on success, or None on failure.
    """
    try:
        QUEUE_DIR.mkdir(parents=True, exist_ok=True)
        queue_path = QUEUE_DIR / filename
        queue_path.write_text(content, encoding="utf-8")

        try:
            update_index(
                content_hash=content_hash,
                stored_at=str(queue_path.relative_to(DATA_ROOT)),
                importance_score=50,
                url=source_ref,
                title=title,
                maturity="seedling",
                routing_type="pending",
                null_capture=null_capture,
            )
        except Exception as idx_err:
            logger.error(
                "web_research_handler: Index update failed, removing orphan: %s",
                idx_err,
            )
            queue_path.unlink(missing_ok=True)
            return None

        return str(queue_path)

    except (PermissionError, OSError) as e:
        logger.error("web_research_handler: Failed to store content (I/O): %s", e)
        return None
    except Exception as e:
        logger.error("web_research_handler: Failed to store content: %s", e)
        return None


def _register_duplicate_url(
    content_hash: str,
    canonical: str,
    url: str,
    content: str,
) -> None:
    """Index a URL against a capture already stored under another URL.

    Writes no file: ``canonical`` already holds these bytes. The entry
    records where the content lives so retrieval and dedup agree.
    """
    try:
        update_index(
            content_hash=content_hash,
            stored_at=canonical,
            importance_score=50,
            url=url,
            title=extract_title_from_content(content, url),
            maturity="seedling",
            routing_type="pending",
        )
    except Exception as idx_err:
        logger.error(
            "web_research_handler: Duplicate-URL index update failed: %s",
            idx_err,
        )


def store_webfetch_content(
    content: str,
    url: str,
    prompt: str,
    null_capture: str | None = None,
) -> str | None:
    """Store WebFetch content to queue and return the stored path.

    Returns the path where content was stored, or None if storage failed.
    """
    now = datetime.now(timezone.utc)
    entry_id = f"{now.strftime('%Y-%m-%d_%H-%M-%S')}_{uuid.uuid4().hex[:8]}"
    title = extract_title_from_content(content, url)
    slug = slugify(title)
    filename = f"webfetch-{slug}-{entry_id}.md"

    content_hash = get_content_hash(content)
    content_preview = content[:500] + "..." if len(content) > 500 else content

    frontmatter = render_frontmatter(
        {
            "queue_entry_id": entry_id,
            "created_at": now,
            "session_type": "auto_capture",
            "source_type": "webfetch",
            "topic": title,
            "status": "pending_review",
            "priority": "medium",
            "url": url,
            "content_hash": content_hash,
            "content_length": len(content),
            "auto_generated": True,
        }
    )
    queue_entry = f"""{frontmatter}

# {title}

## Source

- **URL**: {url}
- **Fetched**: {now.strftime("%Y-%m-%d %H:%M:%S UTC")}
- **Content Length**: {len(content):,} characters

## Fetch Context

**Prompt used**: {prompt or "Not specified"}

## Content Preview

```
{content_preview}
```

## Full Content

<details>
<summary>Click to expand full content ({len(content):,} chars)</summary>

{content}

</details>

{build_eval_table(url, _current_index())}

## Next Actions

- [ ] Review content for accuracy and relevance
- [ ] Score using knowledge-intake rubric
- [ ] Decide on permanent storage location
- [ ] Extract reusable patterns if applicable
- [ ] Archive or delete if not valuable
"""

    return _store_to_queue(
        filename, queue_entry, content_hash, url, title, null_capture=null_capture
    )


def _websearch_content(query: str, results: list[dict[str, str]]) -> tuple[str, str]:
    """Return the rendered result list and the hash a capture is indexed by."""
    results_md = []
    for i, r in enumerate(results[:10], 1):
        title = r.get("title", "Untitled")
        url = r.get("url", "")
        snippet = r.get("snippet", "")
        results_md.append(f"""### {i}. {title}

- **URL**: {url}
- **Snippet**: {snippet}
""")
    results_content = "\n".join(results_md)
    return results_content, get_content_hash(f"{query}|{results_content}")


def store_websearch_results(
    query: str,
    results: list[dict[str, str]],
) -> str | None:
    """Store WebSearch results in the queue and return the path.

    When the same query and results are already indexed, nothing is written
    and the existing capture's path comes back. A caller that announces or
    registers a new capture checks ``get_stored_at`` first.
    """
    if not results:
        return None

    now = datetime.now(timezone.utc)
    entry_id = f"{now.strftime('%Y-%m-%d_%H-%M-%S')}_{uuid.uuid4().hex[:8]}"
    slug = slugify(query)
    filename = f"websearch-{slug}-{entry_id}.md"

    results_content, content_hash = _websearch_content(query, results)
    canonical = get_stored_at(content_hash)
    if canonical is not None:
        # The same query with the same results: the index keeps the first
        # path, so a second file would sit in the queue unindexed.
        return str(DATA_ROOT / canonical)

    frontmatter = render_frontmatter(
        {
            "queue_entry_id": entry_id,
            "created_at": now,
            "session_type": "auto_capture",
            "source_type": "websearch",
            "topic": query,
            "status": "pending_review",
            "priority": "medium",
            "query": query,
            "result_count": len(results),
            "content_hash": content_hash,
            "auto_generated": True,
        }
    )
    queue_entry = f"""{frontmatter}

# WebSearch: {query}

## Search Metadata

- **Query**: {query}
- **Searched**: {now.strftime("%Y-%m-%d %H:%M:%S UTC")}
- **Results**: {len(results)} items captured

## Search Results

{results_content}

{build_eval_table(_first_result_url(results), _current_index())}

## Next Actions

- [ ] Review search results for relevance
- [ ] Fetch full content from promising URLs
- [ ] Extract key findings and patterns
- [ ] Create knowledge entry if valuable
- [ ] Archive or delete if not useful
"""

    return _store_to_queue(
        filename,
        queue_entry,
        content_hash,
        f"{SEARCH_KEY_PREFIX}{query}",
        f"WebSearch: {query}",
    )


_QUEUE_TAIL_BYTES = 64 * 1024


def _recent_intake_pending(query: str) -> bool:
    """Check if research_interceptor already flagged this query for intake.

    Merged from research_storage_prompt.py to avoid redundant prompts.
    """
    queue_path = DATA_ROOT / "data" / "intake_queue.jsonl"
    if not queue_path.exists():
        return False

    try:
        # The last 20 entries, from a bounded tail read: the queue only
        # grows and this runs on every Web tool call.
        with open(queue_path, "rb") as queue:
            size = queue.seek(0, 2)  # end of file
            queue.seek(max(0, size - _QUEUE_TAIL_BYTES))
            # The seek can land inside a character; that line is dropped
            # below, so its broken bytes must not fail the decode.
            tail = queue.read().decode("utf-8", errors="replace")
        lines = tail.strip().splitlines()
        if size > _QUEUE_TAIL_BYTES:
            lines = lines[1:]  # the first line was cut by the seek
        lines = lines[-20:]
        normalized_query = query.lower().strip()
        for line in reversed(lines):
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            # A line that parses but is not a query entry is skipped like
            # one that does not parse: it would otherwise crash this hook
            # on every later WebFetch until someone repaired the file.
            if not isinstance(entry, dict) or not isinstance(entry.get("query"), str):
                continue
            if entry["query"].lower().strip() == normalized_query:
                return True
    # ValueError covers UnicodeDecodeError from a file that is not UTF-8.
    except (OSError, ValueError):
        pass

    return False


def _build_storage_reminder(tool_name: str) -> str:
    """Build a storage reminder message for when auto-capture is not active."""
    skill_ref = "/memory-palace:knowledge-intake"
    return f"Research detected via {tool_name}. Consider storing valuable findings with {skill_ref}"


def _web_entity_id(url: str) -> str:
    """Graph id for a fetched URL.

    A 40-character prefix merged long same-site paths into one entity, so
    the full URL is hashed.
    """
    return "web_" + hashlib.sha256(url.encode()).hexdigest()[:16]


def _handle_webfetch(
    tool_input: dict[str, Any],
    tool_response: dict[str, Any],
    config: dict[str, Any],
    auto_capture: bool,
) -> tuple[list[str], str | None, dict[str, str] | None]:
    """Process a WebFetch tool result.

    Returns ``(context_parts, stored_path, graph_register_kwargs)``.
    ``graph_register_kwargs`` is ``None`` when nothing was stored.
    Exits with code 0 if the fetched content is too short to be valuable.
    """
    context_parts: list[str] = []
    stored_path: str | None = None

    content, url = extract_content_from_webfetch(tool_response)
    url = url or tool_input.get("url", "")
    prompt = tool_input.get("prompt", "")

    failed_status = detect_failed_fetch_status(tool_response, content)
    if failed_status is not None:
        logger.info("Skipping non-2xx fetch (HTTP %s) from %s", failed_status, url)
        context_parts.append(
            f"Memory Palace: Fetch from {url} returned HTTP {failed_status}; not captured.",
        )
        return context_parts, None, None

    if not content or len(content) < 100:
        sys.exit(0)  # Too short to be valuable

    safety_result = is_safe_content(content, config)
    if not safety_result.is_safe:
        context_parts.append(
            f"Memory Palace: Content from {url} skipped - {safety_result.reason}",
        )
        return context_parts, None, None

    if safety_result.should_sanitize and safety_result.sanitized_content:
        content = safety_result.sanitized_content

    content_hash = get_content_hash(content)

    if is_known(url=url):
        if needs_update(content_hash, url=url):
            context_parts.append(
                f"Memory Palace: Content at {url} has changed. "
                "Consider updating the stored knowledge entry.",
            )
        return context_parts, None, None

    canonical = get_stored_at(content_hash)
    if canonical is not None:
        # These exact bytes are already on disk under a different URL
        # (an empty API result, a mirror, a redirect target). Record the
        # new URL against the existing capture instead of writing a
        # second copy of content we already have.
        _register_duplicate_url(content_hash, canonical, url, content)
        context_parts.append(
            f"Memory Palace: Content from {url} is byte-identical to an "
            f"existing capture. Indexed against {Path(canonical).name} "
            "instead of storing a duplicate.",
        )
        return context_parts, None, None

    # Computed here, where tool_response is still structured. Downstream
    # only sees the model's prose summary, which cannot be read reliably
    # for emptiness (issue #649).
    null_capture = detect_null_capture(
        tool_response, content
    ) or detect_unconverted_binary(tool_response, content)

    if auto_capture:
        stored_path = store_webfetch_content(
            content, url, prompt, null_capture=null_capture
        )
        if stored_path:
            prune_queue(QUEUE_DIR)
            context_parts.extend(
                _session_capture_notice(url, Path(stored_path).name, len(content))
            )
        else:
            context_parts.append(
                f"Memory Palace: New web content fetched from {url}. "
                "Auto-capture failed - consider manual knowledge-intake. "
                f"Content length: {len(content)} chars.",
            )
    else:
        context_parts.append(
            f"Memory Palace: New web content fetched from {url}. "
            "Consider running knowledge-intake to evaluate and store if valuable. "
            f"Content length: {len(content)} chars.",
        )

    register_kwargs: dict[str, str] | None = None
    if stored_path:
        register_kwargs = {
            "entity_id": _web_entity_id(url or "unknown"),
            "name": extract_title_from_content(content, url or ""),
        }
    return context_parts, stored_path, register_kwargs


def _partition_by_known(
    results: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split WebSearch results into (new, known) by URL, dropping empty URLs."""
    new_urls: list[dict[str, Any]] = []
    known_urls: list[dict[str, Any]] = []
    for result in results:
        url = result.get("url")
        if not url:
            continue
        target = known_urls if is_known(url=url) else new_urls
        target.append(result)
    return new_urls, known_urls


def _format_new_url_lines(new_urls: list[dict[str, Any]]) -> list[str]:
    """Format up to five new-source result rows for the context output."""
    return [f"  - {r.get('title', 'Untitled')}: {r.get('url')}" for r in new_urls[:5]]


def _screened(text: Any, config: dict[str, Any]) -> str:
    """Return ``text`` as it may be stored, under the checks WebFetch gets.

    Text that fails a check is replaced by the reason, so the hit keeps its
    URL. A lone surrogate, left when page text is cut inside an emoji,
    cannot be written as UTF-8 and becomes ``?``.
    """
    if not isinstance(text, str):
        return ""
    text = text.encode("utf-8", errors="replace").decode("utf-8")
    verdict = is_safe_content(text, config)
    if not verdict.is_safe:
        return f"[not stored: {verdict.reason}]"
    return verdict.sanitized_content or text


def _handle_websearch(
    query: str,
    tool_response: dict[str, Any],
    config: dict[str, Any],
    auto_capture: bool,
) -> tuple[list[str], str | None, dict[str, str] | None]:
    """Process a WebSearch tool result.

    Returns ``(context_parts, stored_path, graph_register_kwargs)``.
    ``graph_register_kwargs`` is ``None`` when nothing was stored.
    """
    context_parts: list[str] = []
    stored_path: str | None = None

    results = [
        {**hit, **{key: _screened(hit[key], config) for key in ("title", "snippet")}}
        for hit in extract_results_from_websearch(tool_response)
    ]
    if not results:
        return context_parts, None, None

    new_urls, known_urls = _partition_by_known(results)

    if auto_capture and new_urls:
        canonical = get_stored_at(_websearch_content(query, results)[1])
        if canonical is not None:
            # store_websearch_results would hand back this path, and reading
            # it as a new store announced and registered the capture again.
            context_parts.append(
                "Memory Palace: this search matches an existing capture, "
                f"{Path(canonical).name}. Not stored again.",
            )
        else:
            stored_path = store_websearch_results(query, results)
            if stored_path:
                prune_queue(QUEUE_DIR)
                if capture_notice_due(_SESSION["id"]):
                    backlog = queue_backlog(QUEUE_DIR)
                    notice = capture_notice(
                        f"search: {query}", Path(stored_path).name, 0, backlog
                    )
                    context_parts.append(
                        notice.replace(
                            ", 0 chars",
                            f", {len(new_urls)} new and {len(known_urls)} known sources",
                        ),
                    )
            else:
                context_parts.append(
                    f"Memory Palace: WebSearch found {len(new_urls)} new sources "
                    "not in memory palace (auto-capture failed):",
                )
                context_parts.extend(_format_new_url_lines(new_urls))
    elif new_urls:
        context_parts.append(
            f"Memory Palace: WebSearch found {len(new_urls)} new sources not in memory palace:",
        )
        context_parts.extend(_format_new_url_lines(new_urls))

    if known_urls:
        context_parts.append(
            f"\nMemory Palace: {len(known_urls)} result(s) already stored. "
            "Check existing knowledge before re-fetching.",
        )

    register_kwargs: dict[str, str] | None = None
    if stored_path:
        register_kwargs = {
            # Hashed like _web_entity_id: a slug is empty for a Korean query.
            "entity_id": "websearch_" + hashlib.sha256(query.encode()).hexdigest()[:16],
            "name": f"WebSearch: {query}",
        }
    return context_parts, stored_path, register_kwargs


def _read_payload() -> tuple[str, dict[str, Any], Any]:
    """Return the tool name, input and response from the hook payload on stdin.

    The payload is outside input. One this hook cannot parse, or whose
    shape it cannot read, is no web-tool event, so the hook exits as it
    does for any other tool.
    """
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        logger.warning("web_research_handler: Failed to parse payload: %s", e)
        sys.exit(0)
    if not isinstance(payload, dict):
        sys.exit(0)
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {})
    if not isinstance(tool_name, str) or not isinstance(tool_input, dict):
        sys.exit(0)
    session_id = payload.get("session_id", "")
    _SESSION["id"] = session_id if isinstance(session_id, str) else ""
    return tool_name, tool_input, payload.get("tool_response", {})


def main() -> None:
    """Run the web research handler hook entry point.

    Routes WebFetch, WebSearch and MCP web tool payloads to dimension-specific
    handlers, then handles graph registration, storage reminders, and
    response shaping.
    """
    tool_name, tool_input, tool_response = _read_payload()

    mcp_hits = search_hits(tool_name, tool_response)
    mcp_pages = fetched_pages(tool_name, tool_input, tool_response)
    native = tool_name in ("WebFetch", "WebSearch")
    if not native and mcp_hits is None and mcp_pages is None:
        sys.exit(0)

    config = get_config()
    if not config.get("enabled", True):
        sys.exit(0)

    feature_flags = dict(config.get("feature_flags") or {})
    if not feature_flags.get("lifecycle", True):
        sys.exit(0)

    auto_capture = feature_flags.get("auto_capture", True)
    query = tool_input.get("query", "") or tool_input.get("prompt", "")
    intake_already_pending = query and _recent_intake_pending(query)

    if mcp_pages is not None:
        # One capture per page. A page under the 100-char floor is skipped
        # here, because _handle_webfetch exits on one.
        outcomes = [
            _handle_webfetch({"url": page["url"]}, page, config, auto_capture)
            for page in mcp_pages
            if len(page["content"]) >= 100
        ]
        # No page: a private server's own fetch tool, a continuation call or
        # a non-web URL. A storage reminder would point at what was kept out.
        if not outcomes:
            sys.exit(0)
    elif tool_name == "WebFetch":
        outcomes = [_handle_webfetch(tool_input, tool_response, config, auto_capture)]
    else:  # WebSearch, or an MCP search whose hits are already parsed
        response = tool_response if mcp_hits is None else {"results": mcp_hits}
        outcomes = [_handle_websearch(query, response, config, auto_capture)]

    context_parts = [part for parts, _, _ in outcomes for part in parts]
    stored_path = next((path for _, path, _ in outcomes if path), None)
    for _, path, register_kwargs in outcomes:
        if path and register_kwargs:
            _try_register_graph_entity(
                palaces_dir=DATA_ROOT / "data" / "palaces",
                entity_id=register_kwargs["entity_id"],
                name=register_kwargs["name"],
                entity_type="web_resource",
            )

    if not stored_path and not intake_already_pending and not context_parts:
        context_parts.append(_build_storage_reminder(tool_name))

    if context_parts:
        response = {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": "\n".join(context_parts),
            },
        }
        print(json.dumps(response))

    sys.exit(0)


if __name__ == "__main__":
    main()
