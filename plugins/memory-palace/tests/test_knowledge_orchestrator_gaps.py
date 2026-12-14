"""Gap tests for KnowledgeOrchestrator: input validation, date fallbacks,
signal handlers, the marginal-value path, and partial state import.
"""

import logging
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from memory_palace.corpus.knowledge_orchestrator import KnowledgeOrchestrator
from memory_palace.corpus.marginal_value import (
    DeltaAnalysis,
    DeltaType,
    IntegrationDecision,
    IntegrationPlan,
    MarginalValueFilter,
    RedundancyCheck,
    RedundancyLevel,
)
from memory_palace.corpus.source_lineage import (
    FullLineage,
    SimpleLineage,
    SourceReference,
    SourceType,
)
from memory_palace.corpus.usage_tracker import UsageSignal

LOGGER_NAME = "memory_palace.corpus.knowledge_orchestrator"


@pytest.fixture
def orchestrator() -> KnowledgeOrchestrator:
    """Create a fresh orchestrator with no marginal-value filter."""
    return KnowledgeOrchestrator()


@pytest.fixture
def web_source() -> SourceReference:
    """Return a web article source, which never forces full lineage by type."""
    return SourceReference(
        source_id="src-web",
        source_type=SourceType.WEB_ARTICLE,
        url="https://example.com/post",
    )


def _plan(decision: IntegrationDecision) -> IntegrationPlan:
    return IntegrationPlan(
        decision=decision, target_entries=[], rationale="test", confidence=0.9
    )


def _redundancy(level: RedundancyLevel) -> RedundancyCheck:
    return RedundancyCheck(
        level=level, overlap_score=0.5, matching_entries=[], reasons=[]
    )


def _delta(value_score: float) -> DeltaAnalysis:
    return DeltaAnalysis(
        delta_type=DeltaType.NOVEL_INSIGHT,
        value_score=value_score,
        novel_aspects=[],
        redundant_aspects=[],
        teaching_delta="",
    )


class TestAssessEntryValidation:
    """Entries without an id are rejected before any scoring."""

    def test_assess_entry_without_id_raises_key_error(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN an entry lacking 'id' WHEN assessed THEN KeyError names the field."""
        with pytest.raises(KeyError, match="Entry must contain 'id' field"):
            orchestrator.assess_entry({"maturity": "growing"})


class TestValidationDateFallbacks:
    """Unparsable dates fall through to the next source, with a warning."""

    def test_invalid_last_validated_falls_back_to_recorded_validation(
        self,
        orchestrator: KnowledgeOrchestrator,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """GIVEN a bad last_validated and a recorded validation THEN recorded wins."""
        orchestrator.decay_model.validate_entry("entry-1")
        entry = {"id": "entry-1", "last_validated": "not-a-date"}

        with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
            resolved = orchestrator._resolve_validation_date(entry, "entry-1")

        assert resolved == orchestrator.decay_model.get_validation_date("entry-1")
        assert "Invalid last_validated date format for entry entry-1" in caplog.text

    def test_non_string_last_validated_is_treated_as_invalid(
        self,
        orchestrator: KnowledgeOrchestrator,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """GIVEN a non-string last_validated THEN TypeError is caught and logged."""
        created = datetime(2026, 1, 2, tzinfo=timezone.utc)
        entry = {
            "id": "entry-1",
            "last_validated": 12345,
            "created_at": created.isoformat(),
        }

        with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
            resolved = orchestrator._resolve_validation_date(entry, "entry-1")

        assert resolved == created
        assert "Invalid last_validated" in caplog.text

    def test_valid_last_validated_is_preferred_over_recorded_validation(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN both a valid last_validated and a recorded one THEN entry wins."""
        orchestrator.decay_model.validate_entry("entry-1")
        explicit = datetime(2020, 5, 5, tzinfo=timezone.utc)

        resolved = orchestrator._resolve_validation_date(
            {"id": "entry-1", "last_validated": explicit.isoformat()}, "entry-1"
        )

        assert resolved == explicit

    def test_invalid_created_at_falls_back_to_now(
        self,
        orchestrator: KnowledgeOrchestrator,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """GIVEN a bad created_at and no other date THEN now is used with a warning."""
        before = datetime.now(timezone.utc)
        entry = {"id": "entry-1", "created_at": "garbage"}

        with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
            resolved = orchestrator._resolve_validation_date(entry, "entry-1")

        assert before <= resolved <= datetime.now(timezone.utc)
        assert "Invalid created_at date format for entry entry-1" in caplog.text

    def test_valid_created_at_is_used_when_nothing_else_is_recorded(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN only created_at THEN it is the validation date."""
        created = datetime.now(timezone.utc) - timedelta(days=30)

        resolved = orchestrator._resolve_validation_date(
            {"id": "entry-1", "created_at": created.isoformat()}, "entry-1"
        )

        assert resolved == created

    def test_invalid_dates_still_yield_a_complete_assessment(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN bad date strings THEN assessment completes instead of raising."""
        entry = {"id": "entry-1", "last_validated": "x", "created_at": "y"}

        assessment = orchestrator.assess_entry(entry)

        assert assessment.entry_id == "entry-1"
        assert 0.0 <= assessment.overall_score <= 1.0


class TestHighUsageRecommendation:
    """Heavily used entries are nominated for evergreen status."""

    def test_high_usage_entry_gets_evergreen_recommendation(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN usage above 0.8 THEN the evergreen recommendation is present."""
        now = datetime.now(timezone.utc).isoformat()
        entry = {"id": "entry-1", "created_at": now, "last_validated": now}
        # Usage is a sigmoid of raw/10: 0.8 needs raw > ~13.9, 30 x 0.5 = 15.
        for _ in range(30):
            orchestrator.record_usage("entry-1", UsageSignal.POSITIVE_FEEDBACK)

        assessment = orchestrator.assess_entry(entry)

        assert assessment.usage_score > 0.8
        assert "High-value content - consider making evergreen" in (
            assessment.recommendations
        )

    def test_moderate_usage_entry_gets_no_evergreen_recommendation(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN neutral usage THEN no evergreen recommendation is made."""
        now = datetime.now(timezone.utc).isoformat()

        assessment = orchestrator.assess_entry(
            {"id": "entry-1", "created_at": now, "last_validated": now}
        )

        assert not any("evergreen" in rec for rec in assessment.recommendations)


class TestRecordUsageSignalHandler:
    """record_usage forwards each event to the configured handler."""

    def test_record_usage_calls_handler_with_context(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN a handler WHEN usage is recorded THEN it gets id, signal, context."""
        calls: list[tuple[str, UsageSignal, dict]] = []
        orchestrator.set_signal_handler(lambda *args: calls.append(args))

        orchestrator.record_usage("entry-1", UsageSignal.CITATION, {"from": "doc"})

        assert calls == [("entry-1", UsageSignal.CITATION, {"from": "doc"})]

    def test_record_usage_passes_empty_dict_when_context_omitted(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN no context THEN the handler receives an empty dict, not None."""
        calls: list[tuple[str, UsageSignal, dict]] = []
        orchestrator.set_signal_handler(lambda *args: calls.append(args))

        orchestrator.record_usage("entry-1", UsageSignal.ACCESS)

        assert calls == [("entry-1", UsageSignal.ACCESS, {})]

    def test_validate_entry_emits_correction_signal_to_handler(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN a handler WHEN an entry is validated THEN CORRECTION is emitted."""
        calls: list[tuple[str, UsageSignal, dict]] = []
        orchestrator.set_signal_handler(lambda *args: calls.append(args))

        orchestrator.validate_entry("entry-1")

        assert calls == [("entry-1", UsageSignal.CORRECTION, {"action": "validated"})]


class TestMarginalValueFilterWiring:
    """The filter is created only when both directories are supplied."""

    def test_filter_is_created_when_both_directories_given(self, tmp_path) -> None:
        """GIVEN corpus and index dirs THEN a MarginalValueFilter is configured."""
        corpus_dir = tmp_path / "corpus"
        index_dir = tmp_path / "index"
        corpus_dir.mkdir()
        index_dir.mkdir()

        orchestrator = KnowledgeOrchestrator(str(corpus_dir), str(index_dir))

        assert isinstance(orchestrator._marginal_filter, MarginalValueFilter)

    @pytest.mark.parametrize(
        "corpus_dir,index_dir",
        [("corpus", None), (None, "index"), (None, None)],
        ids=["corpus-only", "index-only", "neither"],
    )
    def test_filter_is_absent_unless_both_directories_given(
        self, corpus_dir, index_dir
    ) -> None:
        """GIVEN a missing directory THEN no filter is configured."""
        orchestrator = KnowledgeOrchestrator(corpus_dir, index_dir)

        assert orchestrator._marginal_filter is None

    def test_ingest_skips_redundant_content_without_registering_anything(
        self, tmp_path, web_source: SourceReference
    ) -> None:
        """GIVEN the filter decides SKIP THEN no entry id or lineage is created."""
        (tmp_path / "corpus").mkdir()
        (tmp_path / "index").mkdir()
        orchestrator = KnowledgeOrchestrator(
            str(tmp_path / "corpus"), str(tmp_path / "index")
        )
        verdict = (
            _redundancy(RedundancyLevel.EXACT_MATCH),
            None,
            _plan(IntegrationDecision.SKIP),
        )
        calls: list[tuple] = []
        orchestrator.set_signal_handler(lambda *args: calls.append(args))

        with patch.object(
            orchestrator._marginal_filter, "evaluate_content", return_value=verdict
        ):
            entry_id, decision = orchestrator.ingest_with_lineage(
                "same text", "Title", web_source
            )

        assert (entry_id, decision) == ("", IntegrationDecision.SKIP)
        assert orchestrator.lineage_manager.export_lineage() == {}
        assert calls == []

    def test_ingest_passes_content_title_and_tags_to_the_filter(
        self, tmp_path, web_source: SourceReference
    ) -> None:
        """GIVEN a filter WHEN ingesting THEN it is evaluated with the same inputs."""
        (tmp_path / "corpus").mkdir()
        (tmp_path / "index").mkdir()
        orchestrator = KnowledgeOrchestrator(
            str(tmp_path / "corpus"), str(tmp_path / "index")
        )
        verdict = (
            _redundancy(RedundancyLevel.NOVEL),
            None,
            _plan(IntegrationDecision.STANDALONE),
        )

        with patch.object(
            orchestrator._marginal_filter, "evaluate_content", return_value=verdict
        ) as evaluate:
            orchestrator.ingest_with_lineage(
                "body", "Title", web_source, tags=["a", "b"]
            )

        evaluate.assert_called_once_with("body", "Title", ["a", "b"])

    @pytest.mark.parametrize(
        "delta,expected_lineage",
        [
            (_delta(0.9), FullLineage),
            (_delta(0.2), SimpleLineage),
            (None, SimpleLineage),
        ],
        ids=["high-delta-value", "low-delta-value", "no-delta-defaults-to-0.5"],
    )
    def test_delta_value_score_drives_lineage_detail(
        self, tmp_path, web_source: SourceReference, delta, expected_lineage
    ) -> None:
        """GIVEN a delta score THEN it, not the 0.5 default, picks the lineage type."""
        (tmp_path / "corpus").mkdir()
        (tmp_path / "index").mkdir()
        orchestrator = KnowledgeOrchestrator(
            str(tmp_path / "corpus"), str(tmp_path / "index")
        )
        verdict = (
            _redundancy(RedundancyLevel.PARTIAL_OVERLAP),
            delta,
            _plan(IntegrationDecision.MERGE),
        )

        with patch.object(
            orchestrator._marginal_filter, "evaluate_content", return_value=verdict
        ):
            entry_id, decision = orchestrator.ingest_with_lineage(
                "body", "Title", web_source
            )

        assert decision == IntegrationDecision.MERGE
        assert type(orchestrator.lineage_manager.get_lineage(entry_id)) is (
            expected_lineage
        )

    def test_ingest_with_real_filter_stores_novel_content_in_empty_corpus(
        self, tmp_path, web_source: SourceReference
    ) -> None:
        """GIVEN an empty corpus WHEN ingesting THEN content is stored standalone."""
        (tmp_path / "corpus").mkdir()
        (tmp_path / "index").mkdir()
        orchestrator = KnowledgeOrchestrator(
            str(tmp_path / "corpus"), str(tmp_path / "index")
        )

        entry_id, decision = orchestrator.ingest_with_lineage(
            "# Gardening\n\nCompost needs air.", "Compost", web_source
        )

        assert decision == IntegrationDecision.STANDALONE
        assert entry_id.startswith("entry-")


class TestStatisticsBuckets:
    """get_statistics counts each status bucket separately."""

    def test_statistics_count_needs_attention_and_critical_entries(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN healthy, middling and failing entries THEN each lands in a bucket."""
        now = datetime.now(timezone.utc).isoformat()
        long_ago = (datetime.now(timezone.utc) - timedelta(days=3650)).isoformat()
        # Fresh entry with strong usage: overall >= 0.7
        for _ in range(30):
            orchestrator.record_usage("good", UsageSignal.POSITIVE_FEEDBACK)
        # Stale entry with heavy negative usage: overall < 0.4
        for _ in range(30):
            orchestrator.record_usage("bad", UsageSignal.STALE_FLAG)
        # Slightly negative usage on a fresh entry: 0.6 * ~0.45 + 0.4 < 0.7
        for _ in range(5):
            orchestrator.record_usage("middling", UsageSignal.STALE_FLAG)
        entries = [
            {"id": "good", "created_at": now, "last_validated": now},
            {"id": "middling", "created_at": now, "last_validated": now},
            {"id": "bad", "created_at": long_ago, "last_validated": long_ago},
        ]

        stats = orchestrator.get_statistics(entries)

        assessed = {e["id"]: orchestrator.assess_entry(e).status for e in entries}
        assert assessed == {
            "good": "healthy",
            "middling": "needs_attention",
            "bad": "critical",
        }
        assert stats["total_entries"] == 3
        assert stats["healthy_count"] == 1
        assert stats["needs_attention_count"] == 1
        assert stats["critical_count"] == 1

    def test_statistics_for_no_entries_report_zero_averages(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN no entries THEN averages are 0.0 rather than a division error."""
        stats = orchestrator.get_statistics([])

        assert stats["average_usage_score"] == 0.0
        assert stats["average_decay_score"] == 0.0


class TestPartialStateImport:
    """import_state applies only the sections present in the payload."""

    def test_import_state_with_only_lineage_leaves_usage_untouched(
        self, orchestrator: KnowledgeOrchestrator, web_source: SourceReference
    ) -> None:
        """GIVEN a lineage-only payload THEN lineage is restored and usage unchanged."""
        source = orchestrator.lineage_manager
        source.register_lineage(source.create_lineage("entry-9", web_source, 0.1))
        lineage_state = source.export_lineage()
        target = KnowledgeOrchestrator()
        target.record_usage("keep", UsageSignal.ACCESS)

        target.import_state({"lineage": lineage_state})

        assert target.lineage_manager.get_lineage("entry-9") is not None
        assert len(target.usage_tracker.get_events("keep")) == 1

    def test_import_state_with_only_validation_dates_restores_them(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN a validation-only payload THEN the validation date is restored."""
        orchestrator.decay_model.validate_entry("entry-1")
        state = orchestrator.decay_model.export_state()
        target = KnowledgeOrchestrator()

        target.import_state({"validation_dates": state})

        assert target.decay_model.get_validation_date("entry-1") == (
            orchestrator.decay_model.get_validation_date("entry-1")
        )
        assert target.usage_tracker.get_events("entry-1") == []

    def test_import_state_with_empty_payload_changes_nothing(
        self, orchestrator: KnowledgeOrchestrator
    ) -> None:
        """GIVEN an empty payload THEN existing state is preserved."""
        orchestrator.record_usage("entry-1", UsageSignal.ACCESS)

        orchestrator.import_state({})

        assert len(orchestrator.usage_tracker.get_events("entry-1")) == 1
