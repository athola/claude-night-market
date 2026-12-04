"""What the agent said it did becomes a record, or it becomes `unknown`.

Feature: Agent envelopes are parsed into query logs.

As a research session
I want each channel agent's report of its own work recorded
So that an empty channel can be interpreted instead of guessed at

The four channel agents already return `errors` and per-channel
metadata. `skills/research-playbook/SKILL.md` told the orchestrator to parse the
findings and nothing else, so both were dropped at that boundary and no
Python type ever modeled the envelope.

The parse is deliberately tolerant of the four shapes that predate the
standard envelope, because an agent that ignores the new contract
should degrade to a weaker record rather than to no record. What it is
not tolerant of is inventing detail: an envelope with no per-query
breakdown yields one synthesized log marked as such, never a plausible
list of queries nobody ran.
"""

from __future__ import annotations

import pytest

from tome.models import ResearchSession
from tome.synthesis.quality import UNRECORDED_QUERY, channel_outcomes, parse_envelope


def _finding(url: str = "https://example.com/a") -> dict:
    return {
        "source": "github",
        "channel": "code",
        "title": "t",
        "url": url,
        "relevance": 0.5,
        "summary": "s",
    }


class TestStandardEnvelope:
    """Feature: The standardized envelope yields one log per query."""

    @pytest.mark.unit
    def test_per_query_records_are_preserved(self) -> None:
        """Scenario: A conforming agent reports each query it ran.

        Given an envelope carrying a queries list
        When it is parsed
        Then one QueryLog exists per query, with its own count
        Because per-query granularity is what lets a later reader see
             that a channel ran four queries and found nothing, rather
             than that it ran once.
        """
        logs = parse_envelope(
            {
                "channel": "code",
                "findings": [_finding()],
                "errors": [],
                "metadata": {
                    "queries": [
                        {"source": "github", "query": "a", "result_count": 1},
                        {"source": "github", "query": "b", "result_count": 0},
                    ]
                },
            }
        )
        assert [log.query for log in logs] == ["a", "b"]
        assert [log.result_count for log in logs] == [1, 0]
        assert all(log.channel == "code" for log in logs)

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("error", "kind"), [({}, None), ({"message": "boom"}, "source_error")]
    )
    def test_dict_error_without_a_kind(self, error: dict, kind: str | None) -> None:
        """An empty error dict is no error; one without a kind is a source error."""
        (log,) = parse_envelope(
            {
                "channel": "web",
                "queries": [
                    {"source": "s", "query": "q", "result_count": 2, "error": error}
                ],
            }
        )
        assert log.error == kind
        assert log.succeeded is (kind is None)

    @pytest.mark.unit
    def test_structured_error_becomes_the_error_kind(self) -> None:
        """Scenario: A structured error names its kind on the log.

        Given a query entry carrying an error kind
        When it is parsed
        Then the QueryLog carries that kind and is not succeeded
        """
        logs = parse_envelope(
            {
                "channel": "academic",
                "findings": [],
                "errors": [{"kind": "rate_limit", "source": "arxiv", "message": "429"}],
                "metadata": {
                    "queries": [
                        {
                            "source": "arxiv",
                            "query": "q",
                            "result_count": 0,
                            "error": "rate_limit",
                        }
                    ]
                },
            }
        )
        assert logs[0].error == "rate_limit"
        assert logs[0].succeeded is False


class TestLegacyEnvelopes:
    """Feature: Envelopes written before the standard still record something."""

    @pytest.mark.unit
    def test_envelope_without_queries_synthesizes_one_log(self) -> None:
        """Scenario: No per-query breakdown yields one honest log.

        Given an envelope with findings but no queries list
        When it is parsed
        Then exactly one log exists, counting the findings
        And its query text marks itself as unrecorded
        Because the alternative is fabricating query strings. One log
             that admits it does not know what was asked is worth more
             than four that pretend.
        """
        logs = parse_envelope(
            {"channel": "code", "findings": [_finding(), _finding()], "errors": []}
        )
        assert len(logs) == 1
        assert logs[0].result_count == 2
        assert logs[0].query == UNRECORDED_QUERY

    @pytest.mark.unit
    def test_papers_found_is_read_as_a_count(self) -> None:
        """Scenario: literature-reviewer's own key is understood.

        Given an envelope using papers_found rather than results_found
        When it is parsed
        Then the count is taken from it
        Because the four agents disagreed on this key and the parse
             should not punish the channel that chose a different word.
        """
        logs = parse_envelope(
            {
                "channel": "academic",
                "findings": [],
                "errors": [],
                "metadata": {"papers_found": 7},
            }
        )
        assert logs[0].result_count == 7

    @pytest.mark.unit
    def test_bare_string_error_is_classified_not_dropped(self) -> None:
        """Scenario: An untyped error still marks the log failed.

        Given an envelope whose errors are plain strings
        When it is parsed
        Then the synthesized log is marked failed
        Because dropping an unstructured error would read the channel
             as a clean empty search, which is the single worst
             misreading available here.
        """
        logs = parse_envelope(
            {"channel": "academic", "findings": [], "errors": ["arXiv returned 500"]}
        )
        assert logs[0].succeeded is False
        assert logs[0].error == "source_error"

    @pytest.mark.unit
    def test_rate_limit_is_recognized_in_unstructured_text(self) -> None:
        """Scenario: A rate limit is classified from prose as a fallback.

        Given an untyped error mentioning a 429
        When it is parsed
        Then the kind is rate_limit
        Because the two kinds carry different instructions and this
             heuristic recovers the distinction for agents that have
             not adopted the structured form. It is a tolerant-parse
             path, not the contract.
        """
        logs = parse_envelope(
            {
                "channel": "discourse",
                "findings": [],
                "errors": ["HN Algolia returned HTTP 429 Too Many Requests"],
            }
        )
        assert logs[0].error == "rate_limit"

    @pytest.mark.unit
    def test_empty_envelope_yields_a_log_not_silence(self) -> None:
        """Scenario: An agent that reported nothing still leaves a trace.

        Given an envelope with a channel and nothing else
        When it is parsed
        Then one log exists with a zero count and no error
        Because the agent did run. A channel with no log at all derives
             `unknown`, which is reserved for sessions where no agent
             reported, and conflating the two would lose the difference
             between "searched, found nothing" and "never ran".
        """
        logs = parse_envelope({"channel": "triz"})
        assert len(logs) == 1
        assert logs[0].result_count == 0
        assert logs[0].succeeded is True

    @pytest.mark.unit
    def test_missing_channel_is_refused(self) -> None:
        """Scenario: An envelope with no channel cannot be filed.

        Given an envelope lacking a channel
        When it is parsed
        Then it raises
        Because a log with no channel attaches to nothing and would sit
             in the session invisible to every consumer, which is worse
             than a loud failure at the boundary.
        """
        with pytest.raises(ValueError, match="channel"):
            parse_envelope({"findings": []})


class TestTopLevelQueriesAreNotDropped:
    """Scenario: an orchestrator prompt put the query list at top level.

    Found dogfooding the OctoTools research session: a dispatch prompt
    asked for ``{"findings": [...], "queries": [...]}``, the agent obeyed
    it over its own documented envelope, and 27 query records, a canary
    and two rate limits among them, collapsed into one synthesized log.
    The canary's loss alone turns a controlled channel into an
    uncontrolled one.
    """

    @pytest.mark.unit
    def test_top_level_queries_become_one_log_each(self) -> None:
        """
        Given an envelope with queries at the top level and no metadata
        When parsed
        Then each query is its own log, the canary and rate limit intact
        """
        logs = parse_envelope(
            {
                "channel": "academic",
                "findings": [],
                "queries": [
                    {"query": "canary", "source": "canary", "result_count": 1},
                    {
                        "query": "q",
                        "source": "arxiv",
                        "result_count": 0,
                        "error": "rate_limit",
                    },
                ],
            }
        )
        assert [log.source for log in logs] == ["canary", "arxiv"]
        assert logs[1].error == "rate_limit"

    @pytest.mark.unit
    def test_metadata_queries_win_over_top_level(self) -> None:
        """
        Given both shapes are present
        Then the documented metadata.queries is what is read
        """
        logs = parse_envelope(
            {
                "channel": "code",
                "queries": [{"query": "top", "result_count": 1}],
                "metadata": {"queries": [{"query": "meta", "result_count": 2}]},
            }
        )
        assert [log.query for log in logs] == ["meta"]


def test_a_null_result_count_is_read_as_unknown_zero() -> None:
    """GIVEN an agent that reports ``result_count: null`` for a query whose
    output it could not read
    WHEN the envelope is parsed
    THEN the query is logged with a count of 0 instead of crashing the
    session's synthesis
    """
    envelope = {
        "channel": "academic",
        "findings": [],
        "metadata": {
            "queries": [
                {"source": "arxiv", "query": "length control", "result_count": None}
            ]
        },
    }

    (log,) = parse_envelope(envelope)

    assert log.result_count == 0
    assert log.query == "length control"


class TestFindingsTheQueriesDidNotRecord:
    """Feature: A channel that delivered findings is never read as empty.

    The 2026-12-04 pg_vectorsearch session's code agent ran a passing
    canary and topic searches that matched nothing, then read three
    repositories by direct fetch. The fetches were never logged as
    queries, so the channel scored ``empty`` and tome reported a thin
    field for a topic it had three findings on.
    """

    @staticmethod
    def _envelope(topic_counts: list[int], findings: int) -> dict:
        queries = [{"source": "canary", "query": "c", "result_count": 1, "error": None}]
        queries += [
            {"source": "github", "query": f"q{i}", "result_count": n, "error": None}
            for i, n in enumerate(topic_counts)
        ]
        return {
            "channel": "code",
            "findings": [_finding(f"https://example.com/{i}") for i in range(findings)],
            "errors": [],
            "metadata": {"queries": queries},
        }

    @pytest.mark.unit
    def test_unlogged_findings_become_one_unrecorded_log(self) -> None:
        logs = parse_envelope(self._envelope([0, 0], findings=3))
        unrecorded = [q for q in logs if q.query == UNRECORDED_QUERY]
        assert [(q.result_count, q.succeeded) for q in unrecorded] == [(3, True)]

    @pytest.mark.unit
    def test_channel_with_unlogged_findings_is_ok_not_empty(self) -> None:
        session = ResearchSession(
            topic="t",
            domain="d",
            triz_depth="light",
            channels=["code"],
            findings=[],
            query_log=parse_envelope(self._envelope([0, 0], findings=3)),
        )
        assert channel_outcomes(session) == {"code": "ok"}

    @pytest.mark.unit
    def test_recorded_results_add_no_synthetic_log(self) -> None:
        logs = parse_envelope(self._envelope([2, 0], findings=3))
        assert all(q.query != UNRECORDED_QUERY for q in logs)

    @pytest.mark.unit
    def test_zero_findings_stay_empty(self) -> None:
        logs = parse_envelope(self._envelope([0, 0], findings=0))
        assert all(q.query != UNRECORDED_QUERY for q in logs)
