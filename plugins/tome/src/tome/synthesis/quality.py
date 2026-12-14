"""Research quality assessment: gap analysis, outcomes, quality scoring.

A note on what the two families here measure, because conflating them
is the defect this module was extended to fix.

``compute_quality_score`` measures the *search*: how many planned
channels answered, how evenly findings spread across them, how relevant
they were judged. Every term describes the retrieval process.

``channel_outcomes`` measures what the *sources* did: whether a channel
was asked and answered, asked and returned nothing, or never
successfully asked at all. Only that second family can say anything
about the field being researched, and only for channels that ran
cleanly.

A low quality score and a thin field look identical from the outside.
They are not the same claim, and a report that prints one next to the
other invites a reader to treat a bad search as a finding about the
world.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from tome.models import Finding, QueryLog, clean_entities
from tome.synthesis.merger import finding_channels

if TYPE_CHECKING:
    from tome.models import ResearchSession

_CURRENT_YEAR: int = datetime.now(tz=timezone.utc).year

# A channel is "skewed" if it holds more than this fraction of findings.
# unvalidated: no source, never calibrated against labeled topics.
_SKEW_THRESHOLD = 0.75

# Findings older than this many years trigger a recency gap.
# unvalidated: no source, never calibrated against labeled topics.
_RECENCY_GAP_YEARS = 3

# Error kind meaning "the source refused us for volume, not for cause".
# It is separated from other failures because it carries a different
# instruction: re-run, rather than investigate.
RATE_LIMIT = "rate_limit"

# Generic failure: the source was reached and did not answer usefully.
SOURCE_ERROR = "source_error"

# Channel statuses `channel_outcomes` returns. Values are persisted in
# reports, and every reader imports them from here.
OUTCOME_UNKNOWN = "unknown"
OUTCOME_OK = "ok"
OUTCOME_EMPTY = "empty"
OUTCOME_DEGRADED = "degraded"
OUTCOME_ERROR = "error"
OUTCOME_RATE_LIMITED = "rate_limited"
CHANNEL_OUTCOMES = frozenset(
    {
        OUTCOME_UNKNOWN,
        OUTCOME_OK,
        OUTCOME_EMPTY,
        OUTCOME_DEGRADED,
        OUTCOME_ERROR,
        OUTCOME_RATE_LIMITED,
    }
)

# Positive-control statuses `canary_outcomes` returns.
CANARY_PASSED = "pass"
CANARY_FAILED = "fail"
CANARY_ABSENT = "absent"
CANARY_OUTCOMES = frozenset({CANARY_PASSED, CANARY_FAILED, CANARY_ABSENT})

# A QueryLog with this source is a positive control, not a topic query.
# Controls share the log list so one record covers everything the run
# did, and stay distinguishable so a control's hit never inflates the
# topic count it exists to qualify. Consumed by
# tome.synthesis.frontier. It is defined here because channel_outcomes must
# filter on it and the dependency runs that way.
CANARY_SOURCE = "canary"

# Query text for a log synthesized from an envelope that reported no
# per-query breakdown. It is a marker, not a query: the alternative is
# inventing query strings, and a record that quietly fabricates what was
# asked is worse than one that admits it does not know.
UNRECORDED_QUERY = "<unrecorded>"

# Substrings that identify a rate limit inside an unstructured error
# string. Tolerant-parse path only: the contract is a structured
# {kind, source, message} error, and an agent honoring it never reaches
# this. Kept because losing the rate-limit/source-error distinction
# turns a re-runnable gap into an apparent dead end.
# unvalidated: hand-picked from observed agent error text, not measured.
_RATE_LIMIT_HINTS = (
    "rate limit",
    "rate-limit",
    "ratelimit",
    "429",
    "too many requests",
)


def _classify_error_text(text: str) -> str:
    """Map an error string onto an error kind.

    A string that already *is* a kind passes through. The standard
    envelope carries `"error": "rate_limit"` on a query record, and
    running that through the prose heuristic would classify the word
    "rate_limit" as a source error, because it contains none of the
    hint substrings. Recognizing the vocabulary first keeps the
    conforming path exact and leaves the heuristic for real prose.
    """
    lowered = text.lower()
    if lowered in (RATE_LIMIT, SOURCE_ERROR):
        return lowered
    return RATE_LIMIT if any(h in lowered for h in _RATE_LIMIT_HINTS) else SOURCE_ERROR


def _envelope_error_kind(errors: Any) -> str | None:
    """Return the error kind an envelope's `errors` list implies.

    Structured entries win. A rate limit anywhere outranks a generic
    failure, matching ``channel_outcomes``: the reader's next action
    differs, and "re-run this" is the more useful of the two.
    """
    if not errors:
        return None
    kinds: list[str] = []
    for err in errors:
        if isinstance(err, dict):
            kinds.append(str(err.get("kind") or SOURCE_ERROR))
        else:
            kinds.append(_classify_error_text(str(err)))
    return RATE_LIMIT if RATE_LIMIT in kinds else SOURCE_ERROR


def parse_envelope(envelope: dict[str, Any]) -> list[QueryLog]:
    """Turn one channel agent's returned envelope into query logs.

    The envelope is what a channel agent hands back. Findings were the
    only part ever consumed; `errors` and the per-channel metadata were
    dropped at the parse boundary, which is why an empty channel could
    not be told apart from a broken one.

    Shapes accepted, in order of preference:

    1. ``metadata.queries``: a list of per-query records. One log each.
       A top-level ``queries`` list is read the same way when
       ``metadata.queries`` is absent: an orchestrator prompt that
       dictated that shape once cost a session its canary record.
    2. Any count key (``results_found``, ``papers_found``) or, failing
       that, ``len(findings)``. One synthesized log, its query text set
       to ``UNRECORDED_QUERY``.

    Under shape 1, when the recorded non-canary queries report no
    results at all but the channel returned findings, one
    ``UNRECORDED_QUERY`` log carries their count, so a channel that
    delivered evidence never reads as ``empty``. Results are not
    findings, so a nonzero recorded count adds nothing.

    Tolerance is deliberate and bounded. An agent that has not adopted
    the standard envelope degrades to a coarser record, never to no
    record and never to invented detail.

    Raises:
        ValueError: if the envelope names no channel. A log that
            belongs to no channel is invisible to every consumer, so
            failing loudly at the boundary beats filing it nowhere.
    """
    channel = envelope.get("channel")
    if not channel:
        raise ValueError(
            f"envelope names no channel; keys present = {sorted(envelope)}"
        )

    findings = envelope.get("findings") or []
    metadata = envelope.get("metadata") or {}
    envelope_error = _envelope_error_kind(envelope.get("errors"))

    queries = metadata.get("queries") or envelope.get("queries")
    if queries:
        logs: list[QueryLog] = []
        for entry in queries:
            raw_error = entry.get("error")
            kind = (
                _classify_error_text(str(raw_error))
                if raw_error and not isinstance(raw_error, dict)
                # Mirrors _envelope_error_kind: an empty dict is no
                # error, and one without a kind is a source error.
                else (
                    str(raw_error.get("kind") or SOURCE_ERROR)
                    if isinstance(raw_error, dict) and raw_error
                    else None
                )
            )
            logs.append(
                QueryLog(
                    channel=str(channel),
                    query=str(entry.get("query", UNRECORDED_QUERY)),
                    source=str(entry.get("source", channel)),
                    # An agent that could not read a query's output says
                    # so with null; the query still ran and is logged.
                    result_count=int(entry.get("result_count") or 0),
                    error=kind,
                )
            )
        recorded = sum(q.result_count for q in logs if q.source != CANARY_SOURCE)
        if findings and not recorded:
            # The findings came from work the agent did not log, such as a
            # direct fetch of a known URL. Without this record a channel
            # that delivered evidence reads as empty and fakes a thin field.
            logs.append(
                QueryLog(
                    channel=str(channel),
                    query=UNRECORDED_QUERY,
                    source=str(channel),
                    result_count=len(findings),
                )
            )
        return logs

    count = metadata.get("results_found")
    if count is None:
        count = metadata.get("papers_found")
    if count is None:
        count = len(findings)

    return [
        QueryLog(
            channel=str(channel),
            query=UNRECORDED_QUERY,
            source=str(metadata.get("source", channel)),
            result_count=int(count),
            error=envelope_error,
        )
    ]


def channel_outcomes(session: ResearchSession) -> dict[str, str]:
    """Derive what each planned channel actually did.

    Returns one of six statuses per planned channel:

    ``unknown``
        No query record. The session predates query logging, or the
        agent returned no envelope. Nothing may be concluded.
    ``error``
        Every query failed, none on a rate limit.
    ``rate_limited``
        A rate limit was hit and nothing came back. Distinguished from
        ``error`` because it tells the reader to re-run rather than to
        investigate.
    ``degraded``
        Some query failed but results still arrived, typically via a
        fallback source. The findings are real; the coverage is not
        what was asked for, so the channel is not a clean probe.
    ``empty``
        Every query succeeded and none returned a result. This is the
        only status under which absence says something about the field
        rather than about the search.
    ``ok``
        Every query succeeded and results arrived.

    The status is computed, never stored. A session carries the logs;
    anything derived from them is derived on demand, so a stored status
    can never contradict the evidence sitting next to it.
    """
    outcomes: dict[str, str] = {}
    for channel in session.channels:
        # Controls are excluded. A canary that retrieved its known
        # target says the channel works, not that the topic is there,
        # and counting its hit would make every healthy channel look
        # productive: exactly the signal the control exists to create.
        logs = [
            q
            for q in session.query_log
            if q.channel == channel and q.source != CANARY_SOURCE
        ]
        if not logs:
            outcomes[channel] = OUTCOME_UNKNOWN
            continue
        results = sum(q.result_count for q in logs)
        failed = [q for q in logs if not q.succeeded]
        if not failed:
            outcomes[channel] = OUTCOME_OK if results else OUTCOME_EMPTY
        elif results:
            outcomes[channel] = OUTCOME_DEGRADED
        elif any(q.error == RATE_LIMIT for q in failed):
            outcomes[channel] = OUTCOME_RATE_LIMITED
        else:
            outcomes[channel] = OUTCOME_ERROR
    return outcomes


def _entity_is_mentioned(entity: str, findings: list[Finding]) -> bool:
    """Whether any finding's title, summary or URL names the entity.

    Whole-word and case-insensitive, the same word rule as
    ``workflows/research.js``: "Mesh" is not a search for Meshtastic, and
    "Go" is not a hit on "Google". Lookarounds replace ``\\b`` so entities
    ending in punctuation ("C++") still anchor. The haystack is narrower:
    the workflow also reads each channel's ``searched`` text and each
    finding's ``why``, so an entity searched with no hits counts as
    covered there and as a gap here.
    """
    pattern = re.compile(rf"(?<!\w){re.escape(entity)}(?!\w)", re.IGNORECASE)
    return any(pattern.search(f"{f.title} {f.summary} {f.url}") for f in findings)


def identify_gaps(
    findings: list[Finding],
    planned_channels: list[str],
    entities: list[str] | None = None,
) -> dict[str, Any]:
    """Identify gaps in research coverage.

    Checks for:
    - Channels that returned no findings
    - Source diversity (one channel dominating)
    - Recency gaps (all findings are old)
    - Named entities no finding mentions (only when ``entities`` is given)

    Entity coverage exists because a channel plan can be fully answered
    while an option the question names was never searched, and the
    report then rules it out by silence.

    Args:
        findings: The merged findings list.
        planned_channels: Channels that were part of the research plan.
        entities: Products, projects or methods the question names.
            Blank strings are ignored.

    Returns:
        Dict with keys: empty_channels, source_diversity_warning,
        recency_gap. With non-blank ``entities``, also
        uncovered_entities and entity_coverage (covered share, 0.0-1.0).
    """
    # Which planned channels got no results?
    channels_with_results: set[str] = {c for f in findings for c in finding_channels(f)}
    empty_channels = [ch for ch in planned_channels if ch not in channels_with_results]

    # Source diversity: does one channel dominate?
    source_diversity_warning = False
    if findings:
        channel_counts: dict[str, int] = {}
        for f in findings:
            channel_counts[f.channel] = channel_counts.get(f.channel, 0) + 1
        max_count = max(channel_counts.values())
        if max_count / len(findings) > _SKEW_THRESHOLD:
            source_diversity_warning = True

    # Recency gap: are all findings old?
    recency_gap = False
    years: list[int] = [
        int(f.metadata["year"]) for f in findings if f.metadata.get("year") is not None
    ]
    if years and all((_CURRENT_YEAR - y) > _RECENCY_GAP_YEARS for y in years):
        recency_gap = True

    gaps: dict[str, Any] = {
        "empty_channels": empty_channels,
        "source_diversity_warning": source_diversity_warning,
        "recency_gap": recency_gap,
    }

    named = clean_entities(entities)
    if named:
        uncovered = [e for e in named if not _entity_is_mentioned(e, findings)]
        gaps["uncovered_entities"] = uncovered
        gaps["entity_coverage"] = (len(named) - len(uncovered)) / len(named)
    return gaps


def compute_quality_score(
    findings: list[Finding],
    planned_channels: list[str],
) -> float:
    """Compute a composite research quality score.

    Blends three dimensions:
    - Channel coverage (what fraction of planned channels produced results)
    - Source diversity (how evenly distributed across channels)
    - Average relevance (mean relevance of all findings)

    Args:
        findings: The merged findings list.
        planned_channels: Channels that were part of the plan.

    Returns:
        Score in [0.0, 1.0].
    """
    if not findings:
        return 0.0

    # Channel coverage: fraction of planned channels with results
    channels_hit = {c for f in findings for c in finding_channels(f)}
    if planned_channels:
        coverage = len(channels_hit & set(planned_channels)) / len(planned_channels)
    else:
        coverage = 0.0

    # Source diversity: 1 - Herfindahl index (concentration measure)
    channel_counts: dict[str, int] = {}
    for f in findings:
        channel_counts[f.channel] = channel_counts.get(f.channel, 0) + 1
    total = len(findings)
    herfindahl = sum((c / total) ** 2 for c in channel_counts.values())
    diversity = 1.0 - herfindahl

    # Average relevance
    avg_relevance = sum(f.relevance for f in findings) / len(findings)

    # Weighted blend
    score = 0.4 * coverage + 0.3 * diversity + 0.3 * avg_relevance

    return min(score, 1.0)
