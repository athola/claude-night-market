"""The report's cross-reference advice counts every channel behind a finding.

After URL deduplication a kept finding can stand for several channels.
The sentence read only each finding's own channel, so one finding three
channels returned was described as coming from one.
"""

from __future__ import annotations

import pytest

from tests.factories import make_finding
from tome.output.report import _generate_recommendations
from tome.synthesis.merger import merge_findings


@pytest.mark.unit
def test_merged_duplicate_counts_every_channel_that_found_it() -> None:
    url = "https://x.test/repo"
    merged = merge_findings(
        [
            [make_finding(url=url, channel="code", relevance=0.9)],
            [make_finding(url=url, channel="academic", relevance=0.5)],
            [make_finding(url=url, channel="web", relevance=0.4)],
        ]
    )
    assert "across all 3 channel(s)" in _generate_recommendations(merged, "t")


@pytest.mark.unit
def test_distinct_findings_count_their_own_channels() -> None:
    findings = [
        make_finding(url="https://x.test/a", channel="code"),
        make_finding(url="https://x.test/b", channel="discourse"),
    ]
    assert "across all 2 channel(s)" in _generate_recommendations(findings, "t")
