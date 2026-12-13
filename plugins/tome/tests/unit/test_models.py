"""
Feature: Tome core data models

As a research pipeline component
I want well-typed, constructible data models
So that classifiers, planners, and channels can exchange data reliably
"""

from __future__ import annotations

from typing import Any

import pytest

from tome.models import (
    DomainClassification,
    Finding,
    ResearchPlan,
    ResearchSession,
    SessionSummary,
)
from tome.synthesis.merger import finding_channels


class TestDomainClassification:
    """
    Feature: DomainClassification model

    As a domain classifier
    I want a typed container for classification results
    So that downstream planners receive consistent structured data
    """

    @pytest.mark.unit
    def test_construction_with_required_fields(self) -> None:
        """
        Scenario: Construct a classification from required fields
        Given valid domain, depth, weights, and confidence
        When DomainClassification is instantiated
        Then all fields are accessible and match inputs
        """
        weights = {"code": 0.25, "discourse": 0.20, "academic": 0.40, "triz": 0.15}
        dc = DomainClassification(
            domain="algorithm",
            triz_depth="medium",
            channel_weights=weights,
            confidence=0.82,
        )

        assert dc.domain == "algorithm"
        assert dc.triz_depth == "medium"
        assert dc.channel_weights == weights
        assert dc.confidence == 0.82

    @pytest.mark.unit
    def test_channel_weights_are_independent_per_instance(self) -> None:
        """
        Scenario: Each instance owns its own weights dict
        Given two classifications with different weights
        When comparing their channel_weights
        Then they do not share the same dict object
        """
        w1 = {"code": 0.35, "discourse": 0.40, "academic": 0.15, "triz": 0.10}
        w2 = {"code": 0.25, "discourse": 0.15, "academic": 0.35, "triz": 0.25}
        dc1 = DomainClassification("ui-ux", "light", w1, 0.75)
        dc2 = DomainClassification("data-structure", "deep", w2, 0.90)

        assert dc1.channel_weights is not dc2.channel_weights


class TestResearchPlan:
    """
    Feature: ResearchPlan model

    As a research orchestrator
    I want a typed container for planned research channels and budgets
    So that channel runners know what to execute and at what cost
    """

    @pytest.mark.unit
    def test_construction_with_all_channels(self) -> None:
        """
        Scenario: Build a deep research plan with all channels
        Given a deep triz_depth and four active channels
        When ResearchPlan is instantiated
        Then channels list and budget are preserved
        """
        plan = ResearchPlan(
            channels=["code", "discourse", "academic", "triz"],
            weights={"code": 0.25, "discourse": 0.15, "academic": 0.35, "triz": 0.25},
            triz_depth="deep",
            estimated_budget=6000,
        )

        assert plan.channels == ["code", "discourse", "academic", "triz"]
        assert plan.triz_depth == "deep"
        assert plan.estimated_budget == 6000
        assert plan.weights["code"] == 0.25

    @pytest.mark.unit
    def test_construction_with_light_channels(self) -> None:
        """
        Scenario: Build a light plan with only two channels
        Given a light triz_depth and two channels
        When ResearchPlan is instantiated
        Then estimated_budget is the light tier value
        """
        plan = ResearchPlan(
            channels=["code", "discourse"],
            weights={"code": 0.35, "discourse": 0.40, "academic": 0.15, "triz": 0.10},
            triz_depth="light",
            estimated_budget=2000,
        )

        assert plan.channels == ["code", "discourse"]
        assert plan.estimated_budget == 2000
        assert plan.weights["code"] == 0.35


class TestFindingValidation:
    """
    Feature: Finding post-init validation

    As a pipeline consumer
    I want relevance clamped to [0.0, 1.0] and channel validated
    So that invalid data is caught at construction time
    """

    @pytest.mark.unit
    def test_relevance_clamped_above_1(self) -> None:
        """
        Scenario: Relevance exceeds 1.0
        Given a relevance of 1.5
        When Finding is instantiated
        Then relevance is clamped to 1.0
        """
        f = Finding("github", "code", "t", "u", 1.5, "s")
        assert f.relevance == 1.0

    @pytest.mark.unit
    def test_relevance_clamped_below_0(self) -> None:
        """
        Scenario: Relevance is negative
        Given a relevance of -0.3
        When Finding is instantiated
        Then relevance is clamped to 0.0
        """
        f = Finding("github", "code", "t", "u", -0.3, "s")
        assert f.relevance == 0.0

    @pytest.mark.unit
    def test_relevance_within_range_unchanged(self) -> None:
        """
        Scenario: Relevance is within valid range
        Given a relevance of 0.75
        When Finding is instantiated
        Then relevance stays 0.75
        """
        f = Finding("github", "code", "t", "u", 0.75, "s")
        assert f.relevance == 0.75

    @pytest.mark.unit
    def test_relevance_at_boundaries(self) -> None:
        """
        Scenario: Relevance at exact boundaries
        Given relevance of 0.0 and 1.0
        When Finding is instantiated
        Then values are preserved exactly
        """
        f0 = Finding("github", "code", "t", "u", 0.0, "s")
        f1 = Finding("github", "code", "t", "u", 1.0, "s")
        assert f0.relevance == 0.0
        assert f1.relevance == 1.0

    @pytest.mark.unit
    def test_invalid_channel_warns(self) -> None:
        """
        Scenario: Unknown channel name
        Given a channel value of 'invalid'
        When Finding is instantiated
        Then a UserWarning is emitted naming the bad channel
        """
        with pytest.warns(UserWarning, match="Unknown channel.*'invalid'"):
            Finding("github", "invalid", "t", "u", 0.5, "s")

    @pytest.mark.unit
    def test_valid_channels_accepted(self) -> None:
        """
        Scenario: All four valid channels
        Given channels code, discourse, academic, triz
        When Finding is instantiated for each
        Then no error is raised
        """
        for ch in ("code", "discourse", "academic", "triz"):
            f = Finding("src", ch, "t", "u", 0.5, "s")
            assert f.channel == ch


class TestFinding:
    """
    Feature: Finding model

    As a channel runner
    I want a typed container for individual research results
    So that synthesis can aggregate results from multiple sources uniformly
    """

    @pytest.mark.unit
    def test_construction_with_metadata(self) -> None:
        """
        Scenario: Construct a finding with full metadata
        Given all fields including metadata dict
        When Finding is instantiated
        Then all fields are accessible
        """
        finding = Finding(
            source="github",
            channel="code",
            title="example/async-patterns",
            url="https://github.com/example/async-patterns",
            relevance=0.85,
            summary="Async patterns library",
            metadata={"stars": 1200},
        )

        assert finding.source == "github"
        assert finding.channel == "code"
        assert finding.metadata == {"stars": 1200}

    @pytest.mark.unit
    def test_metadata_defaults_to_empty_dict(self) -> None:
        """
        Scenario: Omit metadata on construction
        Given only required fields
        When Finding is instantiated without metadata
        Then metadata is an empty dict, not None
        """
        finding = Finding(
            source="arxiv",
            channel="academic",
            title="A Survey",
            url="https://arxiv.org/abs/1234",
            relevance=0.90,
            summary="A survey paper",
        )

        assert finding.metadata == {}
        assert isinstance(finding.metadata, dict)

    @pytest.mark.unit
    def test_metadata_not_shared_across_instances(self) -> None:
        """
        Scenario: Two findings without metadata have independent dicts
        Given two findings constructed without metadata
        When one's metadata is mutated
        Then the other is unaffected
        """
        f1 = Finding("s1", "code", "t1", "u1", 0.5, "s1")
        f2 = Finding("s2", "code", "t2", "u2", 0.5, "s2")
        f1.metadata["key"] = "value"

        assert "key" not in f2.metadata


class TestFindingMetadataFromAnEnvelope:
    """Findings are built from channel envelopes a model wrote.

    ``metadata`` is an object and ``metadata["channels"]`` a list of channel
    names wherever a finding is built, as ``ResearchSession.entities`` is a
    list of names. A string there was read as a list of letters, and a null
    ``metadata`` crashed every report that counted channels.
    """

    @staticmethod
    def _envelope_finding(metadata: object) -> dict[str, object]:
        return {
            "source": "web",
            "channel": "web",
            "title": "t",
            "url": "https://example.com",
            "relevance": 0.5,
            "summary": "s",
            "metadata": metadata,
        }

    @pytest.mark.unit
    def test_null_metadata_loads_as_empty(self) -> None:
        assert Finding.from_dict(self._envelope_finding(None)).metadata == {}

    @pytest.mark.unit
    def test_non_object_metadata_loads_as_empty(self) -> None:
        assert Finding.from_dict(self._envelope_finding("notes")).metadata == {}

    @pytest.mark.unit
    def test_string_channels_hold_no_channels_not_letters(self) -> None:
        finding = Finding.from_dict(self._envelope_finding({"channels": "code"}))
        assert finding_channels(finding) == {"web"}

    @pytest.mark.unit
    def test_non_string_channel_names_are_dropped(self) -> None:
        finding = Finding.from_dict(
            self._envelope_finding({"channels": ["code", 3, None, "academic"]})
        )
        assert finding.metadata["channels"] == ["code", "academic"]
        assert finding_channels(finding) == {"web", "code", "academic"}

    @pytest.mark.unit
    def test_other_metadata_is_kept_as_given(self) -> None:
        finding = Finding.from_dict(self._envelope_finding({"stars": 3}))
        assert finding.metadata == {"stars": 3}


class TestResearchSession:
    """
    Feature: ResearchSession model

    As the research orchestrator
    I want a session container that tracks topic, findings, and status
    So that session state can be persisted and resumed
    """

    @pytest.mark.unit
    def test_construction_with_defaults(self) -> None:
        """
        Scenario: Create a minimal session
        Given only required fields
        When ResearchSession is instantiated
        Then findings defaults to empty list and status to 'pending'
        """
        session = ResearchSession(
            id="sess-001",
            topic="async python patterns",
            domain="algorithm",
            triz_depth="medium",
            channels=["code", "discourse", "academic"],
        )

        assert session.findings == []
        assert session.status in ("active", "pending")
        assert session.created_at is None

    @pytest.mark.unit
    def test_findings_list_not_shared_across_instances(self) -> None:
        """
        Scenario: Two sessions without explicit findings have independent lists
        Given two sessions constructed without findings
        When one's findings list is appended to
        Then the other session's findings remain empty
        """
        s1 = ResearchSession("s1", "topic1", "algorithm", "medium", ["code"])
        s2 = ResearchSession("s2", "topic2", "algorithm", "medium", ["code"])

        s1.findings.append(Finding("github", "code", "t", "u", 0.5, "summary"))

        assert len(s2.findings) == 0


class TestSessionSummary:
    """
    Feature: SessionSummary model

    As a session listing command
    I want a lightweight summary of a session
    So that lists of sessions can be displayed without loading all findings
    """

    @pytest.mark.unit
    def test_construction_with_required_fields(self) -> None:
        """
        Scenario: Construct a summary from session metadata
        Given id, topic, domain, count, and status
        When SessionSummary is instantiated
        Then all fields are accessible
        """
        summary = SessionSummary(
            id="sess-001",
            topic="async python patterns",
            domain="algorithm",
            finding_count=12,
            status="complete",
        )

        assert summary.id == "sess-001"
        assert summary.finding_count == 12
        assert summary.created_at is None


@pytest.mark.unit
class TestResearchSessionEntities:
    """``entities`` is a list of non-blank names wherever a session is built."""

    @staticmethod
    def _stored(entities: object) -> dict[str, object]:
        return {
            "id": "s1",
            "topic": "t",
            "domain": "d",
            "triz_depth": "light",
            "channels": ["code"],
            "entities": entities,
        }

    def test_string_entities_load_as_no_entities_not_letters(self) -> None:
        session = ResearchSession.from_dict(self._stored("Rust"))
        assert session.entities == []

    def test_null_entities_load_as_no_entities(self) -> None:
        session = ResearchSession.from_dict(self._stored(None))
        assert session.entities == []

    def test_entities_are_stripped_and_blanks_dropped(self) -> None:
        session = ResearchSession.from_dict(self._stored([" Rust ", "", "  ", 3, "Go"]))
        assert session.entities == ["Rust", "Go"]

    def test_constructor_normalizes_entities(self) -> None:
        session = ResearchSession(
            topic="t",
            domain="d",
            triz_depth="light",
            channels=[],
            entities=[" Zig", ""],
        )
        assert session.entities == ["Zig"]

    def test_assigned_entities_are_normalized_like_constructed_ones(self) -> None:
        """The skill told sessions to assign entities, which skipped the
        constructor: a bare string saved as its letters and a number
        crashed the gap check.
        """
        session = ResearchSession.from_dict(self._stored([]))
        bare_string: Any = "Rust"
        session.entities = bare_string
        assert session.to_dict()["entities"] == []
        mixed: Any = [" Rust ", 3, ""]
        session.entities = mixed
        assert session.entities == ["Rust"]
