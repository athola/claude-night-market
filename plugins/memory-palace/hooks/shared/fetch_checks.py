"""Recognize WebFetch responses that carry no usable page.

Each detector reads structural signals only (status fields, tool-emitted
markers, declared MIME type and size) and never the model-written
summary: heuristics on that prose were tried against the live corpus
and deleted real research. The web research hook drops a capture when
any of these returns a reason.
"""

from __future__ import annotations

import re
from typing import Any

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
