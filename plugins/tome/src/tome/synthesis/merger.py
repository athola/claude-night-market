"""Merge and deduplicate findings across channels."""

from __future__ import annotations

from dataclasses import replace

from tome.models import Finding

# Metadata key naming every channel that returned a merged URL, the same
# name ``workflows/research.js`` gives its per-finding channel list.
CHANNELS_KEY = "channels"


def finding_channels(finding: Finding) -> set[str]:
    """Every channel that returned this finding, its own included."""
    return {finding.channel, *finding.metadata.get(CHANNELS_KEY, ())}


def deduplicate(findings: list[Finding]) -> list[Finding]:
    """Remove duplicate findings by URL, keeping the higher-relevance one.

    The kept finding lists every channel that returned the URL under
    ``metadata["channels"]`` when there was more than one. Dropping the
    loser's channel made a channel whose only finding was a duplicate
    read as having found nothing.

    Findings with empty or falsy URLs are always kept (no dedup key).
    Output order follows first URL encounter. Dict insertion order is stable
    in Python 3.7+.
    """
    best: dict[str, Finding] = {}
    found_by: dict[str, set[str]] = {}
    no_url: list[Finding] = []
    for finding in findings:
        url = finding.url
        if not url:
            no_url.append(finding)
            continue
        found_by.setdefault(url, set()).update(finding_channels(finding))
        if url not in best or finding.relevance > best[url].relevance:
            best[url] = finding
    kept: list[Finding] = []
    for url, finding in best.items():
        channels = found_by[url]
        if len(channels) > 1:
            metadata = {**finding.metadata, CHANNELS_KEY: sorted(channels)}
            finding = replace(finding, metadata=metadata)
        kept.append(finding)
    return kept + no_url


def merge_findings(channel_results: list[list[Finding]]) -> list[Finding]:
    """Merge findings from multiple channels into one deduplicated list."""
    flat: list[Finding] = []
    for channel in channel_results:
        flat.extend(channel)
    return deduplicate(flat)
