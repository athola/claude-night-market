"""Tests for the SQLite-backed code knowledge graph."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

import gauntlet.graph as graph_mod
from gauntlet.graph import GraphStore, _sanitize_fts_query, bare_name
from gauntlet.models import EdgeKind, GraphEdge, GraphNode, NodeKind


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "test_graph.db"


@pytest.fixture()
def store(db_path: Path) -> GraphStore:
    s = GraphStore(db_path)
    yield s
    s.close()


def _make_node(
    qn: str = "app.py::main",
    kind: NodeKind = NodeKind.FUNCTION,
    file_path: str = "app.py",
    line_start: int = 1,
    line_end: int = 10,
    **kwargs: object,
) -> GraphNode:
    return GraphNode(
        kind=kind,
        qualified_name=qn,
        file_path=file_path,
        line_start=line_start,
        line_end=line_end,
        language=kwargs.get("language", "python"),
        is_test=kwargs.get("is_test", False),
        file_hash=kwargs.get("file_hash", "abc123"),
    )


def _make_edge(
    kind: EdgeKind = EdgeKind.CALLS,
    source: str = "app.py::main",
    target: str = "app.py::helper",
    file_path: str = "app.py",
) -> GraphEdge:
    return GraphEdge(
        kind=kind,
        source_qn=source,
        target_qn=target,
        file_path=file_path,
    )


class TestGraphStoreNodeCrud:
    """
    Feature: Node CRUD operations

    As a graph consumer
    I want to create, read, update, and delete nodes
    So that the graph reflects the current codebase state
    """

    @pytest.mark.unit
    def test_upsert_and_retrieve_node(self, store: GraphStore) -> None:
        """
        Scenario: Insert a node and retrieve it by qualified name
        Given an empty graph
        When I upsert a function node
        Then I can retrieve it by qualified name
        """
        node = _make_node()
        store.upsert_node(node)
        result = store.get_node("app.py::main")
        assert result is not None
        assert result.qualified_name == "app.py::main"
        assert result.kind == NodeKind.FUNCTION
        assert result.file_path == "app.py"

    @pytest.mark.unit
    def test_upsert_updates_existing_node(self, store: GraphStore) -> None:
        """
        Scenario: Upserting a node with the same qualified name updates it
        Given a node exists in the graph
        When I upsert with the same qualified name but different data
        Then the node is updated, not duplicated
        """
        store.upsert_node(_make_node(line_end=10))
        store.upsert_node(_make_node(line_end=20))
        assert store.node_count() == 1
        result = store.get_node("app.py::main")
        assert result is not None
        assert result.line_end == 20

    @pytest.mark.unit
    def test_get_nodes_in_file(self, store: GraphStore) -> None:
        """
        Scenario: Retrieve all nodes belonging to a file
        Given multiple nodes across two files
        When I query by file path
        Then only nodes from that file are returned
        """
        store.upsert_node(_make_node("a.py::foo", file_path="a.py"))
        store.upsert_node(_make_node("a.py::bar", file_path="a.py"))
        store.upsert_node(_make_node("b.py::baz", file_path="b.py"))

        results = store.get_nodes_in_file("a.py")
        assert len(results) == 2
        qns = {n.qualified_name for n in results}
        assert qns == {"a.py::foo", "a.py::bar"}

    @pytest.mark.unit
    def test_delete_nodes_in_file(self, store: GraphStore) -> None:
        """
        Scenario: Delete all nodes for a file
        Given nodes exist for a file
        When I delete by file path
        Then those nodes are removed and others remain
        """
        store.upsert_node(_make_node("a.py::foo", file_path="a.py"))
        store.upsert_node(_make_node("b.py::bar", file_path="b.py"))
        deleted = store.delete_nodes_in_file("a.py")
        assert deleted == 1
        assert store.node_count() == 1
        assert store.get_node("b.py::bar") is not None

    @pytest.mark.unit
    def test_node_count(self, store: GraphStore) -> None:
        """
        Scenario: Count nodes in the graph
        Given three nodes inserted
        When I check node count
        Then it returns 3
        """
        for i in range(3):
            store.upsert_node(_make_node(f"f.py::fn{i}"))
        assert store.node_count() == 3


class TestGraphStoreEdgeCrud:
    """
    Feature: Edge CRUD operations

    As a graph consumer
    I want to create and query edges between nodes
    So that I can traverse code relationships
    """

    @pytest.mark.unit
    def test_upsert_and_query_edge_by_source(self, store: GraphStore) -> None:
        """
        Scenario: Insert an edge and query by source
        Given an empty graph
        When I insert a CALLS edge
        Then I can find it by source qualified name
        """
        store.upsert_edge(_make_edge())
        results = store.get_edges_by_source("app.py::main")
        assert len(results) == 1
        assert results[0].target_qn == "app.py::helper"
        assert results[0].kind == EdgeKind.CALLS

    @pytest.mark.unit
    def test_upsert_edge_deduplicates(self, store: GraphStore) -> None:
        """
        Scenario: Duplicate edges are not inserted
        Given an edge exists
        When I insert the same edge again
        Then edge count remains 1
        """
        store.upsert_edge(_make_edge())
        store.upsert_edge(_make_edge())
        assert store.edge_count() == 1

    @pytest.mark.unit
    def test_query_edges_by_target(self, store: GraphStore) -> None:
        """
        Scenario: Find all incoming edges to a node
        Given two edges targeting the same node
        When I query by target
        Then both edges are returned
        """
        store.upsert_edge(_make_edge(source="a.py::fn1", target="b.py::shared"))
        store.upsert_edge(_make_edge(source="a.py::fn2", target="b.py::shared"))
        results = store.get_edges_by_target("b.py::shared")
        assert len(results) == 2

    @pytest.mark.unit
    def test_delete_edges_in_file(self, store: GraphStore) -> None:
        """
        Scenario: Delete edges by file path
        Given edges from two files
        When I delete edges for one file
        Then only edges from the other file remain
        """
        store.upsert_edge(_make_edge(file_path="a.py"))
        store.upsert_edge(
            _make_edge(source="b.py::x", target="b.py::y", file_path="b.py")
        )
        deleted = store.delete_edges_in_file("a.py")
        assert deleted == 1
        assert store.edge_count() == 1


class TestGraphStoreAtomicFileStorage:
    """
    Feature: Atomic per-file storage

    As a graph builder
    I want to atomically replace all nodes/edges for a file
    So that partial updates don't corrupt the graph
    """

    @pytest.mark.unit
    def test_store_file_replaces_existing(self, store: GraphStore) -> None:
        """
        Scenario: store_file replaces old data for a file
        Given nodes/edges exist for app.py
        When I call store_file with new data
        Then old data is gone and new data is present
        """
        store.upsert_node(_make_node("app.py::old_fn", file_path="app.py"))
        store.upsert_edge(
            _make_edge(source="app.py::old_fn", target="x", file_path="app.py")
        )

        new_nodes = [_make_node("app.py::new_fn", file_path="app.py")]
        new_edges = [
            _make_edge(source="app.py::new_fn", target="y", file_path="app.py")
        ]
        store.store_file("app.py", new_nodes, new_edges)

        assert store.get_node("app.py::old_fn") is None
        assert store.get_node("app.py::new_fn") is not None
        assert store.edge_count() == 1

    @pytest.mark.unit
    def test_store_file_does_not_affect_other_files(self, store: GraphStore) -> None:
        """
        Scenario: store_file only touches the specified file
        Given nodes in two files
        When I store_file for one
        Then the other file's nodes are untouched
        """
        store.upsert_node(_make_node("b.py::keep", file_path="b.py"))
        store.store_file("a.py", [_make_node("a.py::new", file_path="a.py")], [])
        assert store.get_node("b.py::keep") is not None


class TestGraphStoreStoreFileEdgeCases:
    """
    Feature: store_file edge cases

    As a graph builder
    I want store_file to handle empty inputs gracefully
    So that the graph remains consistent
    """

    @pytest.mark.unit
    def test_store_file_with_empty_lists(self, store: GraphStore) -> None:
        """
        Scenario: store_file with no nodes and no edges
        Given existing data for a file
        When I call store_file with empty lists
        Then existing data for that file is removed
        """
        store.upsert_node(_make_node("a.py::fn", file_path="a.py"))
        store.upsert_edge(
            _make_edge(source="a.py::fn", target="b.py::fn2", file_path="a.py")
        )
        store.store_file("a.py", [], [])
        assert store.get_node("a.py::fn") is None
        assert store.edge_count() == 0


class TestGraphStoreBfsImpactRadius:
    """
    Feature: BFS impact radius

    As a code reviewer
    I want to find all nodes affected by changes in specific files
    So that I know what code to review
    """

    @pytest.mark.unit
    def test_impact_radius_depth_zero(self, store: GraphStore) -> None:
        """
        Scenario: Depth 0 returns only seed nodes
        Given nodes and edges in the graph
        When I compute impact radius with depth=0
        Then only nodes in the changed files are returned
        """
        store.upsert_node(_make_node("a.py::fn", file_path="a.py"))
        store.upsert_node(_make_node("b.py::fn", file_path="b.py"))
        store.upsert_edge(
            _make_edge(source="a.py::fn", target="b.py::fn", file_path="a.py")
        )

        result = store.impact_radius(["a.py"], depth=0)
        qns = {n.qualified_name for n in result}
        assert "a.py::fn" in qns
        assert "b.py::fn" not in qns

    @pytest.mark.unit
    def test_impact_radius_follows_forward_edges(self, store: GraphStore) -> None:
        """
        Scenario: BFS follows outgoing CALLS edges
        Given A calls B calls C
        When I compute impact radius from A's file with depth=2
        Then A, B, and C are all in the result
        """
        store.upsert_node(_make_node("a.py::A", file_path="a.py"))
        store.upsert_node(_make_node("b.py::B", file_path="b.py"))
        store.upsert_node(_make_node("c.py::C", file_path="c.py"))
        store.upsert_edge(
            _make_edge(source="a.py::A", target="b.py::B", file_path="a.py")
        )
        store.upsert_edge(
            _make_edge(source="b.py::B", target="c.py::C", file_path="b.py")
        )

        result = store.impact_radius(["a.py"], depth=2)
        qns = {n.qualified_name for n in result}
        assert qns == {"a.py::A", "b.py::B", "c.py::C"}

    @pytest.mark.unit
    def test_impact_radius_follows_reverse_edges(self, store: GraphStore) -> None:
        """
        Scenario: BFS follows incoming edges (dependents)
        Given B depends on A (B imports A)
        When I compute impact radius from A's file
        Then B is in the result
        """
        store.upsert_node(_make_node("a.py::A", file_path="a.py"))
        store.upsert_node(_make_node("b.py::B", file_path="b.py"))
        store.upsert_edge(
            _make_edge(
                kind=EdgeKind.IMPORTS_FROM,
                source="b.py::B",
                target="a.py::A",
                file_path="b.py",
            )
        )

        result = store.impact_radius(["a.py"], depth=1)
        qns = {n.qualified_name for n in result}
        assert "b.py::B" in qns

    @pytest.mark.unit
    def test_impact_radius_respects_depth_limit(self, store: GraphStore) -> None:
        """
        Scenario: BFS stops at the depth limit
        Given a chain A -> B -> C -> D
        When I compute with depth=1
        Then D is not in the result
        """
        for name, fp in [("A", "a.py"), ("B", "b.py"), ("C", "c.py"), ("D", "d.py")]:
            store.upsert_node(_make_node(f"{fp}::{name}", file_path=fp))
        store.upsert_edge(_make_edge(source="a.py::A", target="b.py::B"))
        store.upsert_edge(_make_edge(source="b.py::B", target="c.py::C"))
        store.upsert_edge(_make_edge(source="c.py::C", target="d.py::D"))

        result = store.impact_radius(["a.py"], depth=1)
        qns = {n.qualified_name for n in result}
        assert "a.py::A" in qns
        assert "b.py::B" in qns
        assert "d.py::D" not in qns


class TestGraphStoreBfsNodeCap:
    """
    Feature: BFS node cap enforcement

    As a system operator
    I want BFS to stop once _MAX_BFS_NODES is reached
    So that large graphs don't cause unbounded memory usage
    """

    @pytest.mark.unit
    def test_bfs_respects_max_nodes_cap(self, store: GraphStore) -> None:
        """
        Scenario: BFS halts when visited count reaches _MAX_BFS_NODES
        Given a long chain longer than the cap (set temporarily to a small value)
        When I compute impact radius with large depth
        Then the result is smaller than the full chain
        """
        original_cap = graph_mod._MAX_BFS_NODES
        graph_mod._MAX_BFS_NODES = 5
        try:
            # Create a chain: n0 -> n1 -> n2 -> ... -> n19
            chain_len = 20
            for i in range(chain_len):
                store.upsert_node(_make_node(f"f{i}.py::fn{i}", file_path=f"f{i}.py"))
            for i in range(chain_len - 1):
                store.upsert_edge(
                    _make_edge(
                        source=f"f{i}.py::fn{i}",
                        target=f"f{i + 1}.py::fn{i + 1}",
                        file_path=f"f{i}.py",
                    )
                )
            result = store.impact_radius(["f0.py"], depth=50)
            # With cap=5, BFS stops expanding once visited reaches 5
            # The chain has 20 nodes; result must be fewer
            assert len(result) < chain_len
        finally:
            graph_mod._MAX_BFS_NODES = original_cap


class TestGraphStoreFts5Search:
    """
    Feature: FTS5 full-text search

    As a developer
    I want to search the graph by function/class name
    So that I can find code without reading every file
    """

    @pytest.mark.unit
    def test_fts_search_finds_matching_node(self, store: GraphStore) -> None:
        """
        Scenario: FTS5 search returns nodes matching a query
        Given a node with qualified name "app.py::UserService"
        When I search for "UserService"
        Then the node is returned
        """
        store.upsert_node(
            _make_node("app.py::UserService", kind=NodeKind.CLASS, file_path="app.py")
        )
        store.rebuild_fts()
        results = store.search_fts("UserService")
        assert len(results) >= 1
        assert results[0].qualified_name == "app.py::UserService"

    @pytest.mark.unit
    def test_fts_search_with_kind_filter(self, store: GraphStore) -> None:
        """
        Scenario: FTS5 search can filter by node kind
        Given a Class and Function with similar names
        When I search with kind="Class"
        Then only the Class is returned
        """
        store.upsert_node(
            _make_node("a.py::User", kind=NodeKind.CLASS, file_path="a.py")
        )
        store.upsert_node(
            _make_node("a.py::get_user", kind=NodeKind.FUNCTION, file_path="a.py")
        )
        store.rebuild_fts()
        results = store.search_fts("user", kind="Class")
        kinds = {str(r.kind) for r in results}
        assert "Function" not in kinds

    @pytest.mark.unit
    def test_fts_updated_by_store_file(self, store: GraphStore) -> None:
        """
        Scenario: FTS index reflects store_file changes without rebuild_fts
        Given a node stored via store_file
        When I search via FTS without calling rebuild_fts
        Then the node is found
        """
        node = _make_node(
            "svc.py::PaymentService", kind=NodeKind.CLASS, file_path="svc.py"
        )
        store.store_file("svc.py", [node], [])
        results = store.search_fts("PaymentService")
        assert len(results) >= 1
        assert results[0].qualified_name == "svc.py::PaymentService"

    @pytest.mark.unit
    def test_fts_fallback_on_broken_index(self, store: GraphStore) -> None:
        """
        Scenario: Search falls back to LIKE when FTS5 index is broken
        Given nodes exist but the FTS5 table is dropped
        When I search
        Then LIKE-based fallback finds matching results
        """
        store.upsert_node(_make_node("app.py::calculate_total"))
        # Drop FTS table to trigger OperationalError fallback
        store._conn.execute("DROP TABLE IF EXISTS nodes_fts")
        results = store.search_fts("calculate_total")
        assert len(results) == 1
        assert results[0].qualified_name == "app.py::calculate_total"


class TestGraphStoreMetadata:
    """
    Feature: Metadata key-value storage

    As a graph manager
    I want to store build metadata (timestamp, commit SHA)
    So that I know when the graph was last updated
    """

    @pytest.mark.unit
    def test_set_and_get_metadata(self, store: GraphStore) -> None:
        store.set_metadata("build_time", "2026-04-04T12:00:00")
        assert store.get_metadata("build_time") == "2026-04-04T12:00:00"

    @pytest.mark.unit
    def test_get_missing_metadata_returns_none(self, store: GraphStore) -> None:
        assert store.get_metadata("nonexistent") is None

    @pytest.mark.unit
    def test_metadata_upsert(self, store: GraphStore) -> None:
        store.set_metadata("version", "1")
        store.set_metadata("version", "2")
        assert store.get_metadata("version") == "2"


class TestSanitizeFtsQuery:
    """Unit tests for FTS5 query sanitization."""

    @pytest.mark.unit
    def test_strips_operators(self) -> None:
        assert (
            _sanitize_fts_query('hello+world-foo*bar("baz")')
            == "hello world foo bar baz"
        )

    @pytest.mark.unit
    def test_collapses_whitespace(self) -> None:
        assert _sanitize_fts_query("  hello   world  ") == "hello world"

    @pytest.mark.unit
    def test_empty_query(self) -> None:
        assert _sanitize_fts_query("") == ""


class TestGraphStoreContextManager:
    """
    Feature: GraphStore context manager protocol

    As a graph consumer
    I want to use GraphStore with a ``with`` statement
    So that the database connection is always released,
    even when exceptions occur inside the block
    """

    @pytest.mark.unit
    def test_context_manager_returns_store(self, db_path: Path) -> None:
        """
        Scenario: ``with GraphStore(path) as g`` yields the store
        Given a fresh database path
        When I enter a with block
        Then the yielded object is a GraphStore and is usable
        """
        with GraphStore(db_path) as g:
            assert isinstance(g, GraphStore)
            g.upsert_node(_make_node())
            assert g.node_count() == 1

    @pytest.mark.unit
    def test_exit_closes_connection(self, db_path: Path) -> None:
        """
        Scenario: Exiting the with block closes the connection
        Given a GraphStore opened as a context manager
        When the with block exits normally
        Then the underlying SQLite connection is closed
        """
        with GraphStore(db_path) as g:
            g.upsert_node(_make_node())

        # After __exit__, any operation on the connection should fail
        with pytest.raises(sqlite3.ProgrammingError):
            g._conn.execute("SELECT 1")

    @pytest.mark.unit
    def test_connection_closed_on_exception(self, db_path: Path) -> None:
        """
        Scenario: Connection is closed even when an exception occurs
        Given a GraphStore opened as a context manager
        When an exception is raised inside the with block
        Then the connection is still closed (no resource leak)
        """
        with pytest.raises(RuntimeError, match="boom"):
            with GraphStore(db_path) as g:
                g.upsert_node(_make_node())
                raise RuntimeError("boom")

        # Connection must be closed despite the exception
        with pytest.raises(sqlite3.ProgrammingError):
            g._conn.execute("SELECT 1")

    @pytest.mark.unit
    def test_operations_fail_after_exit(self, db_path: Path) -> None:
        """
        Scenario: Store operations raise after the context manager exits
        Given a GraphStore that was used as a context manager
        When I attempt to upsert a node after __exit__
        Then a ProgrammingError is raised
        """
        with GraphStore(db_path) as g:
            pass

        with pytest.raises(sqlite3.ProgrammingError):
            g.upsert_node(_make_node())


class TestResolveCallTargets:
    """
    Feature: Resolving call-site names to defining nodes

    As a CALLS-edge consumer (flows, blast radius, perf Tier 3)
    I want only calls that really reach a definition rewritten
    So that `os.walk` is not linked to an unrelated `walk` closure
    """

    def _seed(self, store: GraphStore, target: str) -> None:
        store.upsert_node(_make_node("a.py::main", file_path="a.py"))
        store.upsert_node(_make_node("b.py::_find_cycle.walk", file_path="b.py"))
        store.upsert_node(_make_node("walker.py::walk", file_path="walker.py"))
        store.upsert_edge(
            _make_edge(source="a.py::main", target=target, file_path="a.py")
        )

    @pytest.mark.unit
    def test_module_receiver_call_stays_external_when_no_module_matches(
        self, store: GraphStore
    ) -> None:
        """`os.walk` has candidates named walk, but none lives in os.py."""
        store.upsert_node(_make_node("a.py::main", file_path="a.py"))
        store.upsert_node(_make_node("b.py::_find_cycle.walk", file_path="b.py"))
        store.upsert_edge(_make_edge(source="a.py::main", target="os.walk"))
        assert store.resolve_call_targets() == 0
        targets = [e.target_qn for e in store.get_edges_by_source("a.py::main")]
        assert targets == ["os.walk"]

    @pytest.mark.unit
    def test_module_receiver_call_resolves_to_that_module(
        self, store: GraphStore
    ) -> None:
        """`walker.walk` resolves to the walk defined in walker.py."""
        self._seed(store, "walker.walk")
        assert store.resolve_call_targets() == 1
        targets = [e.target_qn for e in store.get_edges_by_source("a.py::main")]
        assert targets == ["walker.py::walk"]

    @pytest.mark.unit
    def test_bare_call_with_unique_definition_still_resolves(
        self, store: GraphStore
    ) -> None:
        """A bare name matching exactly one definition keeps resolving."""
        store.upsert_node(_make_node("a.py::main", file_path="a.py"))
        store.upsert_node(_make_node("c.py::helper", file_path="c.py"))
        store.upsert_edge(_make_edge(source="a.py::main", target="helper"))
        assert store.resolve_call_targets() == 1
        targets = [e.target_qn for e in store.get_edges_by_source("a.py::main")]
        assert targets == ["c.py::helper"]

    @pytest.mark.unit
    def test_self_method_call_resolves_in_same_file(self, store: GraphStore) -> None:
        """`self.run` resolves to the run defined in the calling file."""
        store.upsert_node(
            _make_node("a.py::Job", kind=NodeKind.CLASS, file_path="a.py")
        )
        store.upsert_node(_make_node("a.py::Job.start", file_path="a.py"))
        store.upsert_node(_make_node("a.py::Job.run", file_path="a.py"))
        store.upsert_edge(
            _make_edge(source="a.py::Job.start", target="self.run", file_path="a.py")
        )
        assert store.resolve_call_targets() == 1
        targets = [e.target_qn for e in store.get_edges_by_source("a.py::Job.start")]
        assert targets == ["a.py::Job.run"]


class TestResolveCallTargetsReceivers:
    """Receivers the first fix mishandled."""

    @pytest.mark.unit
    def test_module_call_does_not_resolve_to_a_local_function_of_that_name(
        self, store: GraphStore
    ) -> None:
        """`os.walk` in a file that defines `walk` is still the stdlib call."""
        store.upsert_node(_make_node("a.py::main", file_path="a.py"))
        store.upsert_node(_make_node("a.py::walk", file_path="a.py"))
        store.upsert_edge(
            _make_edge(source="a.py::main", target="os.walk", file_path="a.py")
        )
        store.resolve_call_targets()
        targets = [e.target_qn for e in store.get_edges_by_source("a.py::main")]
        assert targets == ["os.walk"]

    @pytest.mark.unit
    def test_instance_receiver_resolves_to_a_unique_method(
        self, store: GraphStore
    ) -> None:
        """`graph.upsert` reaches the one class method named upsert."""
        store.upsert_node(_make_node("a.py::main", file_path="a.py"))
        store.upsert_node(
            _make_node("g.py::Graph", kind=NodeKind.CLASS, file_path="g.py")
        )
        store.upsert_node(_make_node("g.py::Graph.upsert", file_path="g.py"))
        store.upsert_edge(_make_edge(source="a.py::main", target="graph.upsert"))
        assert store.resolve_call_targets() == 1
        targets = [e.target_qn for e in store.get_edges_by_source("a.py::main")]
        assert targets == ["g.py::Graph.upsert"]

    @pytest.mark.unit
    def test_instance_receiver_never_resolves_to_a_nested_function(
        self, store: GraphStore
    ) -> None:
        """A closure is not reachable through any receiver."""
        store.upsert_node(_make_node("a.py::main", file_path="a.py"))
        store.upsert_node(_make_node("b.py::_find_cycle", file_path="b.py"))
        store.upsert_node(_make_node("b.py::_find_cycle.walk", file_path="b.py"))
        store.upsert_edge(_make_edge(source="a.py::main", target="tree.walk"))
        assert store.resolve_call_targets() == 0

    @pytest.mark.unit
    def test_package_receiver_resolves_to_its_init(self, store: GraphStore) -> None:
        """`pkg.helper` reaches the helper defined in pkg/__init__.py."""
        store.upsert_node(_make_node("a.py::main", file_path="a.py"))
        store.upsert_node(
            _make_node("pkg/__init__.py::helper", file_path="pkg/__init__.py")
        )
        store.upsert_edge(_make_edge(source="a.py::main", target="pkg.helper"))
        assert store.resolve_call_targets() == 1
        targets = [e.target_qn for e in store.get_edges_by_source("a.py::main")]
        assert targets == ["pkg/__init__.py::helper"]


class TestResolveCallTargetsScope:
    """
    Feature: a call only resolves to a definition its syntax can reach

    A false CALLS edge inflates blast radius and pensive's Tier 3
    severity upgrade, so an unreachable candidate must stay unresolved.
    """

    @pytest.mark.unit
    def test_bare_call_never_resolves_to_a_method_in_another_file(
        self, store: GraphStore
    ) -> None:
        """A bare `open()` cannot reach `Store.open`."""
        store.upsert_node(_make_node("app.py::main", file_path="app.py"))
        store.upsert_node(
            _make_node("db.py::Store", kind=NodeKind.CLASS, file_path="db.py")
        )
        store.upsert_node(_make_node("db.py::Store.open", file_path="db.py"))
        store.upsert_edge(
            _make_edge(source="app.py::main", target="open", file_path="app.py")
        )
        assert store.resolve_call_targets() == 0

    @pytest.mark.unit
    def test_bare_call_resolves_to_the_free_function_beside_a_same_named_method(
        self, store: GraphStore
    ) -> None:
        """`run()` reaches b.py::run; `Job.run` is not a second candidate."""
        store.upsert_node(_make_node("app.py::main", file_path="app.py"))
        store.upsert_node(_make_node("b.py::run", file_path="b.py"))
        store.upsert_node(
            _make_node("db.py::Job", kind=NodeKind.CLASS, file_path="db.py")
        )
        store.upsert_node(_make_node("db.py::Job.run", file_path="db.py"))
        store.upsert_edge(
            _make_edge(source="app.py::main", target="run", file_path="app.py")
        )
        assert store.resolve_call_targets() == 1
        targets = [e.target_qn for e in store.get_edges_by_source("app.py::main")]
        assert targets == ["b.py::run"]

    @pytest.mark.unit
    def test_bare_call_never_resolves_to_a_method_in_the_same_file(
        self, store: GraphStore
    ) -> None:
        """A bare `run()` inside app.py cannot reach `Job.run` in app.py."""
        store.upsert_node(_make_node("app.py::main", file_path="app.py"))
        store.upsert_node(
            _make_node("app.py::Job", kind=NodeKind.CLASS, file_path="app.py")
        )
        store.upsert_node(_make_node("app.py::Job.run", file_path="app.py"))
        store.upsert_edge(
            _make_edge(source="app.py::main", target="run", file_path="app.py")
        )
        assert store.resolve_call_targets() == 0

    @pytest.mark.unit
    def test_self_call_never_resolves_to_a_module_level_function(
        self, store: GraphStore
    ) -> None:
        """`self.helper()` cannot reach a module-level `helper` in the file."""
        store.upsert_node(
            _make_node("app.py::Job", kind=NodeKind.CLASS, file_path="app.py")
        )
        store.upsert_node(_make_node("app.py::Job.start", file_path="app.py"))
        store.upsert_node(_make_node("app.py::helper", file_path="app.py"))
        store.upsert_edge(
            _make_edge(
                source="app.py::Job.start", target="self.helper", file_path="app.py"
            )
        )
        assert store.resolve_call_targets() == 0


class TestSearchInputIsData:
    """A search string is text to find, never FTS5 or LIKE syntax."""

    @pytest.mark.unit
    @pytest.mark.parametrize("query", ["UserService:", "UserService^", "(UserService"])
    def test_punctuation_does_not_turn_the_search_into_a_syntax_error(
        self, store: GraphStore, query: str
    ) -> None:
        store.upsert_node(_make_node("app.py::UserService", kind=NodeKind.CLASS))
        store.rebuild_fts()
        names = [n.qualified_name for n in store.search_fts(query)]
        assert names == ["app.py::UserService"]

    @pytest.mark.unit
    def test_match_expression_quotes_every_token(self) -> None:
        assert (
            graph_mod._fts_match_expression('a.b NOT c:"d') == '"a" "b" "NOT" "c" "d"'
        )

    @pytest.mark.unit
    def test_like_fallback_treats_wildcards_as_literal(self, store: GraphStore) -> None:
        store.upsert_node(_make_node("m.py::a_c", file_path="m.py"))
        store.upsert_node(_make_node("m.py::abc", file_path="m.py"))
        store.upsert_node(_make_node("m.py::rate50%", file_path="m.py"))
        underscore = [n.qualified_name for n in store._fallback_like_search("a_c")]
        percent = [n.qualified_name for n in store._fallback_like_search("50%")]
        assert underscore == ["m.py::a_c"]
        assert percent == ["m.py::rate50%"]


class TestDeletesLeaveNoSearchRows:
    """Deleting a file's nodes removes their search rows too."""

    @pytest.mark.unit
    @pytest.mark.parametrize("method", ["delete_files", "delete_nodes_in_file"])
    def test_deleted_nodes_leave_no_fts_rows(
        self, store: GraphStore, method: str
    ) -> None:
        store.upsert_node(_make_node("gone.py::f", file_path="gone.py"))
        store.upsert_node(_make_node("kept.py::g", file_path="kept.py"))
        store.rebuild_fts()
        if method == "delete_files":
            store.delete_files(["gone.py"])
        else:
            store.delete_nodes_in_file("gone.py")
        rows = store._conn.execute(
            "SELECT COUNT(*) FROM nodes_fts WHERE file_path = ?", ("gone.py",)
        ).fetchone()
        assert rows[0] == 0
        kept = store._conn.execute(
            "SELECT COUNT(*) FROM nodes_fts WHERE file_path = ?", ("kept.py",)
        ).fetchone()
        assert kept[0] == 1


@pytest.mark.parametrize(
    ("qualified_name", "expected"),
    [
        ("pkg/mod.py::Class.method", "method"),
        ("pkg/mod.py::func", "func"),
        ("Class.method", "method"),
        ("plain", "plain"),
    ],
)
def test_bare_name_keeps_the_part_after_the_last_separator(
    qualified_name: str, expected: str
) -> None:
    """Scenario: a qualified name reduces to its short name.

    Given a name with ``::``, ``.``, both, or neither
    When bare_name reads it
    Then it returns the part after the last separator, or the name itself.
    """
    assert bare_name(qualified_name) == expected


class TestPerFileDeletesUseAnIndex:
    """A build replaces every changed file, so each per-file delete must be a
    lookup. A scan per file makes one build cost files times nodes.
    """

    @staticmethod
    def _delete_plans(store: GraphStore, action) -> list[str]:
        statements: list[str] = []
        store._conn.set_trace_callback(statements.append)
        try:
            action()
        finally:
            store._conn.set_trace_callback(None)
        return [
            row[3]
            for sql in statements
            if sql.lstrip().upper().startswith("DELETE")
            for row in store._conn.execute("EXPLAIN QUERY PLAN " + sql)
        ]

    @pytest.mark.unit
    def test_store_file_and_delete_files_never_scan(self, store: GraphStore) -> None:
        store.store_file(
            "src/a/b.py", [_make_node("src/a/b.py::f", file_path="src/a/b.py")], []
        )
        plans = self._delete_plans(
            store,
            lambda: store.store_file(
                "src/a/b.py", [_make_node("src/a/b.py::g", file_path="src/a/b.py")], []
            ),
        )
        plans += self._delete_plans(store, lambda: store.delete_files(["src/a/b.py"]))
        assert plans, "no DELETE was traced"
        scans = [p for p in plans if p.startswith("SCAN") and not p.endswith(":M5")]
        assert scans == []

    @pytest.mark.unit
    def test_indexed_fts_delete_spares_a_path_that_contains_this_one(
        self, store: GraphStore
    ) -> None:
        store.store_file("a/b.py", [_make_node("a/b.py::f", file_path="a/b.py")], [])
        store.store_file(
            "x/a/b.py", [_make_node("x/a/b.py::f", file_path="x/a/b.py")], []
        )
        store.delete_files(["a/b.py"])
        assert [n.qualified_name for n in store.search_fts("f")] == ["x/a/b.py::f"]

    @pytest.mark.unit
    def test_a_path_without_words_is_still_removed_from_search(
        self, store: GraphStore
    ) -> None:
        store.store_file("_/-", [_make_node("_/-::f", file_path="_/-")], [])
        store.delete_files(["_/-"])
        rows = store._conn.execute("SELECT COUNT(*) FROM nodes_fts").fetchone()
        assert rows[0] == 0
