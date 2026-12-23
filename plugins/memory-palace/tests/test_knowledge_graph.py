"""Tests for the SQLite-backed knowledge graph."""

from __future__ import annotations

import sqlite3
from sqlite3 import ProgrammingError

import pytest

from memory_palace.knowledge_graph import KnowledgeGraph


@pytest.fixture
def graph() -> KnowledgeGraph:
    """Create an in-memory knowledge graph for testing."""
    g = KnowledgeGraph(":memory:")
    yield g
    g.close()


class TestSchemaAndLifecycle:
    """Schema creation and connection lifecycle."""

    def test_creates_tables_on_init(self, graph: KnowledgeGraph) -> None:
        """Opening a fresh database lays down the full schema, not a lazy subset."""
        tables = graph.table_names()
        for expected in [
            "entities",
            "residencies",
            "triples",
            "synapses",
            "journeys",
            "waypoints",
        ]:
            assert expected in tables, f"Missing table: {expected}"

    def test_init_drops_the_retired_tier_assignments_table(self, tmp_path) -> None:
        """A database written before the tier subsystem was deleted loses its table."""
        db = tmp_path / "graph.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE tier_assignments (entity_id TEXT PRIMARY KEY)")
        conn.commit()
        conn.close()

        with KnowledgeGraph(str(db)) as g:
            assert "tier_assignments" not in g.table_names()

    def test_context_manager(self) -> None:
        """Used as a context manager the graph opens usable and closes clean."""
        with KnowledgeGraph(":memory:") as g:
            assert g.entity_count() == 0
        # connection closed after exit -- calling again should fail
        with pytest.raises(ProgrammingError):
            g.entity_count()

    def test_node_count_empty(self, graph: KnowledgeGraph) -> None:
        """A new graph reports zero for both entities and synapses."""
        assert graph.entity_count() == 0
        assert graph.synapse_count() == 0


class TestEntityCRUD:
    """Entity create, read, update, delete."""

    def test_upsert_and_get(self, graph: KnowledgeGraph) -> None:
        """An upserted entity reads back with the fields it was given."""
        graph.upsert_entity(
            entity_id="e001",
            entity_type="concept",
            name="Dependency Injection",
            metadata={"domain": "architecture"},
        )
        entity = graph.get_entity("e001")
        assert entity is not None
        assert entity["name"] == "Dependency Injection"
        assert entity["entity_type"] == "concept"

    def test_upsert_updates_existing(self, graph: KnowledgeGraph) -> None:
        """A second upsert on the same id overwrites in place rather than inserting a duplicate."""
        graph.upsert_entity(entity_id="e001", entity_type="concept", name="Old Name")
        graph.upsert_entity(entity_id="e001", entity_type="concept", name="New Name")
        entity = graph.get_entity("e001")
        assert entity["name"] == "New Name"
        assert graph.entity_count() == 1

    def test_get_nonexistent_returns_none(self, graph: KnowledgeGraph) -> None:
        """A missing id yields None rather than raising."""
        assert graph.get_entity("nonexistent") is None

    def test_get_entities_by_type(self, graph: KnowledgeGraph) -> None:
        """Filtering by type returns exactly the members of that type."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="A")
        graph.upsert_entity(entity_id="e2", entity_type="decision", name="B")
        graph.upsert_entity(entity_id="e3", entity_type="concept", name="C")
        concepts = graph.get_entities_by_type("concept")
        assert len(concepts) == 2
        assert {e["entity_id"] for e in concepts} == {"e1", "e3"}


class TestResidencies:
    """Entity-palace residency management."""

    def test_add_and_get_residency(self, graph: KnowledgeGraph) -> None:
        """A residency records which palace an entity lives in."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="DI")
        graph.add_residency(
            entity_id="e1",
            palace_id="p1",
            room_id="room-arch",
            role="curator",
        )
        residencies = graph.get_residencies(entity_id="e1")
        assert len(residencies) == 1
        assert residencies[0]["palace_id"] == "p1"
        assert residencies[0]["role"] == "curator"

    def test_multiple_residencies(self, graph: KnowledgeGraph) -> None:
        """One entity may reside in several palaces at once."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="DI")
        graph.add_residency(entity_id="e1", palace_id="p1", role="curator")
        graph.add_residency(entity_id="e1", palace_id="p2", role="messenger")
        residencies = graph.get_residencies(entity_id="e1")
        assert len(residencies) == 2

    def test_get_residents_in_palace(self, graph: KnowledgeGraph) -> None:
        """The reverse lookup lists everything living in a palace."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="A")
        graph.upsert_entity(entity_id="e2", entity_type="concept", name="B")
        graph.add_residency(entity_id="e1", palace_id="p1", role="curator")
        graph.add_residency(entity_id="e2", palace_id="p1", role="patron")
        graph.add_residency(entity_id="e2", palace_id="p2", role="patron")
        residents = graph.get_residents_in_palace("p1")
        assert len(residents) == 2

    def test_duplicate_residency_ignored(self, graph: KnowledgeGraph) -> None:
        """Recording the same residency twice leaves a single row."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="A")
        graph.add_residency(entity_id="e1", palace_id="p1", role="curator")
        graph.add_residency(entity_id="e1", palace_id="p1", role="curator")
        assert len(graph.get_residencies(entity_id="e1")) == 1


class TestTriples:
    """Temporal triples with validity windows."""

    def test_temporal_validity(self, graph: KnowledgeGraph) -> None:
        """A triple with no end date counts as still active."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="A")
        graph.upsert_entity(entity_id="e2", entity_type="concept", name="B")
        graph.add_triple(
            subject_id="e1",
            predicate="uses",
            object_id="e2",
            valid_from="2025-01-01T00:00:00",
            valid_to="2025-06-01T00:00:00",
        )
        graph.add_triple(
            subject_id="e1",
            predicate="uses",
            object_id="e2",
            valid_from="2025-06-01T00:00:00",
        )
        # Only the second triple should be active (no valid_to)
        active = graph.get_active_triples_from("e1")
        assert len(active) == 1
        assert active[0]["valid_to"] is None or active[0]["valid_to"] == ""


class TestSynapses:
    """Weighted synapse links with strength mechanics."""

    def test_create_synapse(self, graph: KnowledgeGraph) -> None:
        """A new synapse starts at its floor strength and gets a usable id."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="A")
        graph.upsert_entity(entity_id="e2", entity_type="concept", name="B")
        syn_id = graph.create_synapse(source_id="e1", target_id="e2")
        assert syn_id > 0
        synapse = graph.get_synapse(syn_id)
        assert synapse["strength"] == pytest.approx(0.1)
        assert synapse["traversal_count"] == 0

    def test_strengthen_synapse(self, graph: KnowledgeGraph) -> None:
        """Traversal raises strength and increments the traversal count together."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="A")
        graph.upsert_entity(entity_id="e2", entity_type="concept", name="B")
        syn_id = graph.create_synapse(source_id="e1", target_id="e2")
        graph.strengthen_synapse(syn_id, delta=0.1)
        synapse = graph.get_synapse(syn_id)
        assert synapse["strength"] == pytest.approx(0.2)
        assert synapse["traversal_count"] == 1

    def test_strength_capped_at_one(self, graph: KnowledgeGraph) -> None:
        """Repeated traversal saturates at 1.0 rather than growing without bound."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="A")
        graph.upsert_entity(entity_id="e2", entity_type="concept", name="B")
        syn_id = graph.create_synapse(source_id="e1", target_id="e2")
        for _ in range(20):
            graph.strengthen_synapse(syn_id, delta=0.1)
        synapse = graph.get_synapse(syn_id)
        assert synapse["strength"] <= 1.0

    def test_get_synapses_from(self, graph: KnowledgeGraph) -> None:
        """Outgoing lookup returns every synapse leaving a node."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="A")
        graph.upsert_entity(entity_id="e2", entity_type="concept", name="B")
        graph.upsert_entity(entity_id="e3", entity_type="concept", name="C")
        graph.create_synapse(source_id="e1", target_id="e2")
        graph.create_synapse(source_id="e1", target_id="e3")
        synapses = graph.get_synapses_from("e1")
        assert len(synapses) == 2

    def test_get_synapses_to_returns_incoming_synapses(
        self, graph: KnowledgeGraph
    ) -> None:
        """get_synapses_to must return synapses whose target_id matches.

        Renders use incoming synapse direction so KnowledgeGraph must expose
        this query via public API rather than forcing callers to access
        the private _conn attribute directly (MP-004).
        """
        graph.upsert_entity(entity_id="src1", entity_type="concept", name="Src1")
        graph.upsert_entity(entity_id="src2", entity_type="concept", name="Src2")
        graph.upsert_entity(entity_id="tgt", entity_type="concept", name="Tgt")
        graph.create_synapse(source_id="src1", target_id="tgt")
        graph.create_synapse(source_id="src2", target_id="tgt")
        graph.create_synapse(source_id="src1", target_id="src2")  # unrelated

        synapses = graph.get_synapses_to("tgt")

        assert len(synapses) == 2
        target_ids = {s["target_id"] for s in synapses}
        assert target_ids == {"tgt"}

    def test_get_synapses_to_empty_when_no_incoming(
        self, graph: KnowledgeGraph
    ) -> None:
        """get_synapses_to must return empty list when entity has no incoming synapses."""
        graph.upsert_entity(entity_id="lone", entity_type="concept", name="Lone")
        assert graph.get_synapses_to("lone") == []


class TestJourneys:
    """Journey and waypoint tracking."""

    def test_create_journey(self, graph: KnowledgeGraph) -> None:
        """A journey is opened against the entity that travels it."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="Traveler")
        journey_id = graph.create_journey(
            entity_id="e1",
            trigger="cross-palace search",
        )
        assert journey_id > 0
        journey = graph.get_journey(journey_id)
        assert journey["entity_id"] == "e1"
        assert journey["outcome"] is None or journey["outcome"] == ""

    def test_add_waypoint(self, graph: KnowledgeGraph) -> None:
        """A waypoint records which palace the journey passed through."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="Traveler")
        journey_id = graph.create_journey(entity_id="e1", trigger="search")
        graph.add_waypoint(
            journey_id=journey_id,
            sequence=1,
            palace_id="p1",
            room_id="room-a",
            entity_delta='{"learned": ["new fact"]}',
            palace_delta='{"deposited": ["knowledge"]}',
        )
        waypoints = graph.get_waypoints(journey_id)
        assert len(waypoints) == 1
        assert waypoints[0]["palace_id"] == "p1"
        assert waypoints[0]["sequence"] == 1

    def test_complete_journey(self, graph: KnowledgeGraph) -> None:
        """Completing stamps the outcome and the finish time."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="Traveler")
        journey_id = graph.create_journey(entity_id="e1", trigger="search")
        graph.complete_journey(journey_id, outcome="enriched")
        journey = graph.get_journey(journey_id)
        assert journey["outcome"] == "enriched"
        assert journey["completed_at"] != ""


class TestFTS:
    """Full-text search via FTS5."""

    def test_search_entities(self, graph: KnowledgeGraph) -> None:
        """Full-text search finds an entity by a word from its body."""
        graph.upsert_entity(
            entity_id="e1",
            entity_type="concept",
            name="Dependency Injection Pattern",
        )
        graph.upsert_entity(
            entity_id="e2",
            entity_type="decision",
            name="Use PostgreSQL for storage",
        )
        results = graph.search("injection")
        assert len(results) >= 1
        assert results[0]["entity_id"] == "e1"

    def test_reupsert_and_rename_keep_one_search_row(
        self, graph: KnowledgeGraph
    ) -> None:
        """An update replaces the entity's index row instead of adding one."""
        graph.upsert_entity(entity_id="e1", entity_type="palace", name="Alpha Room")
        graph.upsert_entity(entity_id="e1", entity_type="palace", name="Alpha Room")
        graph.upsert_entity(entity_id="e1", entity_type="palace", name="Beta Hall")

        assert graph.search("alpha") == []
        assert [r["entity_id"] for r in graph.search("beta")] == ["e1"]

    def test_search_empty_query(self, graph: KnowledgeGraph) -> None:
        """An empty query returns nothing rather than everything."""
        results = graph.search("")
        assert results == []

    def test_search_no_results(self, graph: KnowledgeGraph) -> None:
        """A term matching nothing returns an empty list."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="Foo")
        results = graph.search("nonexistent")
        assert results == []


class TestEdgeCases:
    """Edge cases and fallback paths."""

    def test_search_with_special_characters(self, graph: KnowledgeGraph) -> None:
        """FTS punctuation cannot break the query into a syntax error."""
        graph.upsert_entity("e1", "concept", "Test (special)")
        # Bare parentheses are FTS5 grouping syntax; the query must still match
        results = graph.search("(special)")
        assert [row["entity_id"] for row in results] == ["e1"]

    def test_upsert_entity_with_none_metadata(self, graph: KnowledgeGraph) -> None:
        """Absent metadata is stored without raising."""
        graph.upsert_entity("e1", "concept", "Test", metadata=None)
        entity = graph.get_entity("e1")
        assert entity is not None
        assert entity["metadata"] == "{}"

    def test_get_synapse_nonexistent(self, graph: KnowledgeGraph) -> None:
        """A missing synapse id yields None."""
        assert graph.get_synapse(9999) is None

    def test_get_journey_nonexistent(self, graph: KnowledgeGraph) -> None:
        """A missing journey id yields None."""
        assert graph.get_journey(9999) is None


class TestBulkOperations:
    """Batch inserts and counts."""

    def test_counts(self, graph: KnowledgeGraph) -> None:
        """Entity and synapse counts are tracked independently."""
        graph.upsert_entity(entity_id="e1", entity_type="concept", name="A")
        graph.upsert_entity(entity_id="e2", entity_type="concept", name="B")
        graph.create_synapse(source_id="e1", target_id="e2")
        assert graph.entity_count() == 2
        assert graph.synapse_count() == 1


def test_search_falls_back_to_like_when_fts_index_is_unusable() -> None:
    """Search still finds entities when the FTS table has gone missing.

    GIVEN a graph whose FTS table was dropped after an entity was stored
    WHEN the entity name is searched
    THEN the entity is found through the LIKE fallback with rank 0.0.
    """
    with KnowledgeGraph(":memory:") as graph:
        graph.upsert_entity("e1", "concept", "alpha beta")
        graph._conn.execute("DROP TABLE entities_fts")

        rows = graph.search("alpha")

    assert [(r["entity_id"], r["rank"]) for r in rows] == [("e1", 0.0)]


class TestUpsertSearchRowDeleteIsIndexed:
    """Each upsert drops the entity's old search row. An equality filter on an
    FTS5 column reads every row, so intake slowed as the graph grew.
    """

    @staticmethod
    def _fts_delete_plans(graph: KnowledgeGraph, entity_id: str) -> list[str]:
        statements: list[str] = []
        graph._conn.set_trace_callback(statements.append)
        try:
            graph.upsert_entity(entity_id, "concept", "Renamed")
        finally:
            graph._conn.set_trace_callback(None)
        return [
            row[3]
            for sql in statements
            if sql.lstrip().upper().startswith("DELETE FROM ENTITIES_FTS")
            for row in graph._conn.execute("EXPLAIN QUERY PLAN " + sql)
        ]

    def test_the_old_row_is_found_through_the_index(self) -> None:
        """The upsert's delete plans as an FTS index lookup, not a full scan."""
        graph = KnowledgeGraph(":memory:")
        graph.upsert_entity("topic:graph-search", "concept", "Graph search")
        plans = self._fts_delete_plans(graph, "topic:graph-search")
        assert plans
        assert not any(p.endswith("INDEX 0:") for p in plans)
        graph.close()

    def test_an_id_contained_in_another_leaves_the_other_searchable(self) -> None:
        """A phrase match on a short id spares the longer id that contains it."""
        graph = KnowledgeGraph(":memory:")
        graph.upsert_entity("graph", "concept", "Short")
        graph.upsert_entity("graph-search", "concept", "Long")
        graph.upsert_entity("graph", "concept", "Shorter")
        rows = graph._conn.execute(
            "SELECT entity_id, name FROM entities_fts ORDER BY entity_id"
        ).fetchall()
        assert [tuple(r) for r in rows] == [
            ("graph", "Shorter"),
            ("graph-search", "Long"),
        ]
        graph.close()

    def test_an_id_without_words_still_has_one_row(self) -> None:
        """An id with no words to match falls back to the exact delete."""
        graph = KnowledgeGraph(":memory:")
        graph.upsert_entity("--", "concept", "A")
        graph.upsert_entity("--", "concept", "B")
        rows = graph._conn.execute("SELECT name FROM entities_fts").fetchall()
        assert [r[0] for r in rows] == ["B"]
        graph.close()
