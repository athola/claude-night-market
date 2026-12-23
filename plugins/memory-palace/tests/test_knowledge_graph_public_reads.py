"""Public read methods that replace direct ``_conn`` access by callers."""

from __future__ import annotations

import pytest

from memory_palace.knowledge_graph import KnowledgeGraph


@pytest.fixture
def graph() -> KnowledgeGraph:
    """Create an in-memory knowledge graph for testing."""
    g = KnowledgeGraph(":memory:")
    yield g
    g.close()


def _entities(graph: KnowledgeGraph, *entity_ids: str) -> None:
    for entity_id in entity_ids:
        graph.upsert_entity(entity_id, "concept", f"Name {entity_id}")


class TestGetEntitySummaries:
    """get_entity_summaries returns the fields a listing view needs."""

    def test_returns_id_type_and_name(self, graph: KnowledgeGraph) -> None:
        """Each summary carries the entity's id, type and display name."""
        graph.upsert_entity("a", "decision", "Alpha")

        assert graph.get_entity_summaries() == [
            {"entity_id": "a", "entity_type": "decision", "name": "Alpha"}
        ]


class TestGetSynapseEdges:
    """get_synapse_edges returns the graph's weighted edges."""

    def test_returns_source_target_and_strength(self, graph: KnowledgeGraph) -> None:
        """An edge reports both endpoints and its stored strength."""
        _entities(graph, "a", "b")
        graph.create_synapse("a", "b", strength=0.4)

        assert graph.get_synapse_edges() == [
            {"source_id": "a", "target_id": "b", "strength": pytest.approx(0.4)}
        ]


class TestSearchMalformedQuery:
    """search survives FTS syntax errors in user-typed queries."""

    def test_unbalanced_quote_still_returns_fts_ranked_results(
        self, graph: KnowledgeGraph
    ) -> None:
        """A stray quote still returns rows ranked by bm25 from the FTS index."""
        if not graph._has_fts:
            pytest.skip("FTS5 unavailable")
        graph.upsert_entity("e1", "concept", "foo bar")

        rows = graph.search('foo"')

        assert [r["entity_id"] for r in rows] == ["e1"]
        # The LIKE fallback reports a constant 0.0 rank; bm25 does not.
        assert rows[0]["rank"] != 0.0
