"""Regression tests for the December 2026 math review of gauntlet scoring."""

from __future__ import annotations

from pathlib import Path

import pytest

from gauntlet.blast_radius import compute_risk_score
from gauntlet.communities import calculate_cohesion
from gauntlet.flows import CachedGraphReads, compute_criticality, is_tested
from gauntlet.graph import GraphStore
from gauntlet.models import EdgeKind, GraphEdge, GraphNode, NodeKind


@pytest.fixture()
def store(tmp_path: Path) -> GraphStore:
    s = GraphStore(tmp_path / "test.db")
    yield s
    s.close()


def _fn(qn: str, kind: NodeKind = NodeKind.FUNCTION) -> GraphNode:
    return GraphNode(
        kind=kind,
        qualified_name=qn,
        file_path=qn.split("::", maxsplit=1)[0],
        line_start=0,
        line_end=10,
        language="python",
        is_test=kind == NodeKind.TEST,
    )


def _tested_and_untested(store: GraphStore) -> tuple[GraphNode, GraphNode]:
    tested, untested = _fn("app.py::parse"), _fn("app.py::render")
    for node in (tested, untested, _fn("tests/test_app.py::test_parse", NodeKind.TEST)):
        store.upsert_node(node)
    store.upsert_edge(
        GraphEdge(
            kind=EdgeKind.CALLS,
            source_qn="tests/test_app.py::test_parse",
            target_qn="app.py::parse",
        )
    )
    return tested, untested


@pytest.mark.unit
def test_gt_m1_a_test_call_counts_as_coverage(store: GraphStore) -> None:
    """No producer emits TESTED_BY, so a call from a test is the coverage."""
    tested, untested = _tested_and_untested(store)
    assert is_tested(tested.qualified_name, store)
    assert not is_tested(untested.qualified_name, store)
    assert is_tested(tested.qualified_name, CachedGraphReads(store))


@pytest.mark.unit
def test_gt_m1_risk_score_rewards_test_coverage(store: GraphStore) -> None:
    tested, untested = _tested_and_untested(store)
    assert compute_risk_score(tested, store) < compute_risk_score(untested, store)


@pytest.mark.unit
def test_gt_m1_criticality_test_gap_sees_test_calls(store: GraphStore) -> None:
    tested, untested = _tested_and_untested(store)
    assert compute_criticality([tested], store, max_depth=0) < compute_criticality(
        [untested], store, max_depth=0
    )


@pytest.mark.unit
def test_gt_m2_depth_factor_uses_depth_not_node_count(store: GraphStore) -> None:
    """Ten callees of one entry point are a shallow flow, not a deep one."""
    nodes = [_fn(f"app.py::fn{i}") for i in range(10)]
    for node in nodes:
        store.upsert_node(node)
    shallow = compute_criticality(nodes, store, max_depth=1)
    deep = compute_criticality(nodes, store, max_depth=10)
    assert deep - shallow == pytest.approx(0.09)


@pytest.mark.unit
def test_gt_m3_file_containment_is_not_external_coupling() -> None:
    """A file node is never in a community, so its CONTAINS edge is not coupling."""
    edges = [
        GraphEdge(kind=EdgeKind.CONTAINS, source_qn="app.py", target_qn="app.py::A"),
        GraphEdge(kind=EdgeKind.CALLS, source_qn="app.py::A", target_qn="app.py::b"),
    ]
    community = {"app.py::A", "app.py::b"}
    assert calculate_cohesion(community, edges, ignore_qns={"app.py"}) == 1.0
    assert calculate_cohesion(community, edges) == 0.5
