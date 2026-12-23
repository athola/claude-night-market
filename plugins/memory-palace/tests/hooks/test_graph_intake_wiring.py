"""Tests for Issue #393: graph wiring in intake hooks.

Verifies that web_research_handler, local_doc_processor, and
session_lifecycle create graph entities and run link prediction
after storing knowledge items. All graph calls must be wrapped
in try/except so hooks never crash.
"""

from __future__ import annotations

import json
import sys
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from memory_palace.knowledge_graph import KnowledgeGraph

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
HOOKS_DIR = PLUGIN_ROOT / "hooks"

if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

import local_doc_processor  # noqa: E402 - sys.path modified above
import session_lifecycle  # noqa: E402 - sys.path modified above
import web_research_handler  # noqa: E402 - sys.path modified above

# ---------------------------------------------------------------------------
# web_research_handler graph wiring
# ---------------------------------------------------------------------------


class TestWebResearchHandlerGraphWiring:
    """Graph entity creation and link prediction in web_research_handler."""

    def _webfetch_payload(self, url: str, content: str) -> dict:
        return {
            "tool_name": "WebFetch",
            "tool_input": {"url": url, "prompt": "research"},
            "tool_response": {"content": content, "url": url},
        }

    def test_hook_does_not_crash_when_graph_unavailable(self, tmp_path: Path) -> None:
        """Hook must exit cleanly even if KnowledgeGraph import fails."""
        payload = self._webfetch_payload(
            "https://example.com/article",
            "x" * 200,
        )

        config = {
            "enabled": True,
            "feature_flags": {"lifecycle": True, "auto_capture": True},
        }

        with (
            patch.object(sys, "stdin", StringIO(json.dumps(payload))),
            patch("web_research_handler.get_config", return_value=config),
            patch(
                "web_research_handler.is_safe_content",
                return_value=MagicMock(
                    is_safe=True,
                    should_sanitize=False,
                    sanitized_content=None,
                ),
            ),
            patch("web_research_handler.is_known", return_value=False),
            patch(
                "web_research_handler.store_webfetch_content",
                return_value=str(tmp_path / "stored.md"),
            ),
            # Block the graph import and let the real registration run, so
            # the degradation path is what this test exercises.
            patch.dict("sys.modules", {"memory_palace.knowledge_graph": None}),
            patch(
                "web_research_handler._try_register_graph_entity",
                wraps=web_research_handler._try_register_graph_entity,
            ) as register_spy,
            pytest.raises(SystemExit) as exc_info,
        ):
            web_research_handler.main()

        assert exc_info.value.code == 0
        assert register_spy.call_count == 1

    def test_try_register_graph_entity_does_not_raise_on_import_error(
        self,
    ) -> None:
        """_try_register_graph_entity is a no-op when graph unavailable."""
        with patch.dict("sys.modules", {"memory_palace.knowledge_graph": None}):
            # Should not raise even if import fails
            try:
                web_research_handler._try_register_graph_entity(
                    palaces_dir=Path("/nonexistent"),
                    entity_id="test_id",
                    name="Test Entity",
                    entity_type="web_resource",
                )
            except Exception as exc:
                pytest.fail(f"_try_register_graph_entity raised: {exc}")

    def test_try_register_graph_entity_succeeds_with_valid_db(
        self, tmp_path: Path
    ) -> None:
        """_try_register_graph_entity creates entity when graph available."""
        db_path = tmp_path / "knowledge_graph.db"
        graph = KnowledgeGraph(str(db_path))
        graph.close()

        web_research_handler._try_register_graph_entity(
            palaces_dir=tmp_path,
            entity_id="web_123",
            name="Test Article",
            entity_type="web_resource",
        )

        graph2 = KnowledgeGraph(str(db_path))
        entity = graph2.get_entity("web_123")
        graph2.close()

        assert entity is not None
        assert entity["name"] == "Test Article"
        assert entity["entity_type"] == "web_resource"


# ---------------------------------------------------------------------------
# local_doc_processor graph wiring
# ---------------------------------------------------------------------------


class TestLocalDocProcessorGraphWiring:
    """Graph entity creation in local_doc_processor."""

    def test_try_register_graph_entity_does_not_raise(self, tmp_path: Path) -> None:
        """_try_register_graph_entity is safe when graph is unavailable."""
        with patch.dict("sys.modules", {"memory_palace.knowledge_graph": None}):
            try:
                local_doc_processor._try_register_graph_entity(
                    palaces_dir=Path("/nonexistent"),
                    entity_id="doc_id",
                    name="My Doc",
                    entity_type="local_doc",
                )
            except Exception as exc:
                pytest.fail(f"_try_register_graph_entity raised: {exc}")

    def test_try_register_graph_entity_creates_entity(self, tmp_path: Path) -> None:
        """_try_register_graph_entity writes entity to graph DB."""
        db_path = tmp_path / "knowledge_graph.db"
        graph = KnowledgeGraph(str(db_path))
        graph.close()

        local_doc_processor._try_register_graph_entity(
            palaces_dir=tmp_path,
            entity_id="doc_001",
            name="Architecture Notes",
            entity_type="local_doc",
        )

        graph2 = KnowledgeGraph(str(db_path))
        entity = graph2.get_entity("doc_001")
        graph2.close()

        assert entity is not None
        assert entity["entity_type"] == "local_doc"


# ---------------------------------------------------------------------------
# session_lifecycle graph wiring
# ---------------------------------------------------------------------------


class TestSessionLifecycleGraphWiring:
    """Journey completion and link prediction in session_lifecycle."""

    def test_graph_wiring_does_not_create_a_missing_db(self, tmp_path: Path) -> None:
        """Graph section is a no-op when the DB does not exist yet."""
        palaces_dir = tmp_path / "palaces"
        palaces_dir.mkdir()

        session_lifecycle._try_record_journey_completion(
            palaces_dir=palaces_dir,
            session_id="test_session",
            tools_used=["WebFetch", "Read"],
        )

        assert not (palaces_dir / "knowledge_graph.db").exists()

    def test_graph_wiring_swallows_a_graph_error(self, tmp_path: Path) -> None:
        """A failure inside journey recording must not crash the Stop hook."""
        palaces_dir = tmp_path / "palaces"
        palaces_dir.mkdir()
        KnowledgeGraph(str(palaces_dir / "knowledge_graph.db")).close()

        with patch(
            "memory_palace.journey_tracker.JourneyTracker.start_journey",
            side_effect=RuntimeError("graph locked"),
        ) as start:
            session_lifecycle._try_record_journey_completion(
                palaces_dir=palaces_dir,
                session_id="test_session",
                tools_used=["WebFetch", "Read"],
            )

        start.assert_called_once()

    def test_graph_wiring_records_journey_when_db_available(
        self, tmp_path: Path
    ) -> None:
        """Journey completion recorded to graph when DB exists."""
        palaces_dir = tmp_path / "palaces"
        palaces_dir.mkdir()
        db_path = palaces_dir / "knowledge_graph.db"

        # Pre-create DB
        graph = KnowledgeGraph(str(db_path))
        graph.upsert_entity("session_entity", "session", "Test Session")
        graph.close()

        session_lifecycle._try_record_journey_completion(
            palaces_dir=palaces_dir,
            session_id="test_session",
            tools_used=["WebFetch", "Read"],
        )

        # WebFetch and Read are cross-palace tools, so one completed
        # journey is recorded for the session
        graph2 = KnowledgeGraph(str(db_path))
        journeys = graph2._conn.execute("SELECT * FROM journeys").fetchall()
        graph2.close()
        assert len(journeys) == 1
        assert "completed" in tuple(journeys[0])

    def test_journey_is_recorded_without_networkx(self, tmp_path: Path) -> None:
        """Link prediction needs networkx; the journey record does not.

        The Python 3.9 hook environment has no networkx, and importing the
        analyzer first dropped the journey along with the predictions.
        """
        palaces_dir = tmp_path / "palaces"
        palaces_dir.mkdir()
        db_path = palaces_dir / "knowledge_graph.db"
        KnowledgeGraph(str(db_path)).close()

        with patch.dict(
            "sys.modules",
            {"networkx": None, "memory_palace.graph_analyzer": None},
        ):
            session_lifecycle._try_record_journey_completion(
                palaces_dir=palaces_dir,
                session_id="no_networkx",
                tools_used=["WebFetch"],
            )

        graph = KnowledgeGraph(str(db_path))
        journeys = graph._conn.execute("SELECT * FROM journeys").fetchall()
        graph.close()
        assert len(journeys) == 1


class TestOneGraphRegistration:
    """Both intake hooks register through one shared helper.

    The two hooks held byte-identical copies that differed only in the
    label written to stderr, so the label is now the only argument
    that varies.
    """

    @pytest.mark.parametrize(
        ("hook", "helper"),
        [
            # local_doc_processor imports the helper at call time, after
            # its fast paths, so the patch goes where the name is defined.
            (local_doc_processor, "shared.graph_entity.try_register_graph_entity"),
            (web_research_handler, "web_research_handler.try_register_graph_entity"),
        ],
        ids=["local_doc_processor", "web_research_handler"],
    )
    def test_each_hook_passes_its_own_label(self, hook: object, helper: str) -> None:
        """The wrapper names the hook, so a skipped write says where.

        GIVEN an intake hook
        WHEN its registration wrapper is called
        THEN the shared helper receives the entity and the hook's name.
        """
        with patch(helper) as shared:
            hook._try_register_graph_entity(Path("/p"), "e1", "Name", "doc")

        shared.assert_called_once_with(
            Path("/p"), "e1", "Name", "doc", source=hook.__name__
        )

    def test_a_skipped_write_is_reported_under_the_label(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A graph that cannot open is logged with the caller's label.

        GIVEN a palaces path that is a file, so no database can open
        WHEN an entity is registered
        THEN the skip reaches stderr under the caller's label.
        """
        from shared.graph_entity import try_register_graph_entity

        blocker = tmp_path / "not-a-dir"
        blocker.write_text("")

        try_register_graph_entity(blocker, "e1", "Name", "doc", source="probe")

        assert "probe: graph wiring skipped" in capsys.readouterr().err

    def test_link_predictions_are_reported_under_the_label(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN a graph that opens and an analyzer with suggestions
        WHEN an entity is registered
        THEN the suggestions reach stderr under the caller's label.

        The analyzer arrives as a stand-in module. Patching the real
        memory_palace.graph_analyzer imports it, which imports networkx,
        and hooks run under a system Python 3.9 that does not have it.
        """
        from shared.graph_entity import try_register_graph_entity  # noqa: PLC0415 - hooks dir joins sys.path at module import

        analyzer = MagicMock()
        analyzer.return_value.predict_links.return_value = [("a", "b", 0.9)]
        stand_in = MagicMock(PalaceGraphAnalyzer=analyzer)
        with patch.dict(sys.modules, {"memory_palace.graph_analyzer": stand_in}):
            try_register_graph_entity(tmp_path, "e1", "Name", "doc", source="probe")

        assert "probe: link predictions: [('a', 'b', 0.9)]" in capsys.readouterr().err

    def test_a_failed_link_prediction_is_reported_not_swallowed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN an analyzer whose prediction raises ValueError
        WHEN an entity is registered
        THEN the failure reaches stderr under the caller's label
        AND the call returns normally.

        The handler used to be ``except Exception: pass``, so a broken
        analyzer left no trace at all.
        """
        from shared.graph_entity import try_register_graph_entity

        analyzer = MagicMock()
        analyzer.return_value.predict_links.side_effect = ValueError("no edges")
        stand_in = MagicMock(PalaceGraphAnalyzer=analyzer)
        with patch.dict(sys.modules, {"memory_palace.graph_analyzer": stand_in}):
            try_register_graph_entity(tmp_path, "e1", "Name", "doc", source="probe")

        assert "probe: link prediction skipped: no edges" in capsys.readouterr().err


class TestPartialReadsAreNotIndexed:
    """A Read with offset or limit holds a slice, not the document."""

    @pytest.mark.parametrize("window", [{"limit": 40}, {"offset": 100}])
    def test_a_partial_read_is_never_judged_as_a_changed_document(
        self, window: dict, capsys: pytest.CaptureFixture
    ) -> None:
        """Hashing the slice told the model an unchanged doc had changed."""
        payload = {
            "tool_name": "Read",
            "tool_input": {"file_path": "/docs/guide.md", **window},
            "tool_response": "x" * 200,
        }

        def must_not_run() -> dict:
            raise AssertionError("a partial read reached the change check")

        with (
            patch("sys.stdin", StringIO(json.dumps(payload))),
            patch("shared.config.get_config", must_not_run),
            pytest.raises(SystemExit) as stopped,
        ):
            local_doc_processor.main()

        assert stopped.value.code == 0
        assert capsys.readouterr().out == ""
