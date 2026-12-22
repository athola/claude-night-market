"""Call chain tracing and flow criticality scoring."""

from __future__ import annotations

from collections import deque

from gauntlet.constants import SECURITY_KEYWORDS
from gauntlet.graph import GraphStore, bare_name
from gauntlet.models import EdgeKind, GraphEdge, GraphNode, NodeKind, Resolution

_CONVENTIONAL_ENTRY_NAMES = {
    "main",
    "__main__",
    "run",
    "start",
    "init",
    "setup",
    "execute",
    "serve",
    "app",
    "cli",
}

_ENTRY_PREFIXES = ("test_", "handle_", "on_", "do_")

_MAX_FLOW_NODES = 1000

# A flow with fewer nodes than this is a single call and is not worth storing.
_MIN_NONTRIVIAL_FLOW_NODES = 2


def detect_entry_points(graph: GraphStore) -> list[GraphNode]:
    """Find execution entry points in the graph.

    Entry points are functions that:
    1. Have no incoming CALLS edges (true roots), OR
    2. Have conventional entry point names, OR
    3. Are test functions
    """
    all_nodes = graph.get_all_nodes()

    entries: list[GraphNode] = []
    for node in all_nodes:
        if node.kind in (NodeKind.FILE, NodeKind.CLASS, NodeKind.TYPE):
            continue

        # Test functions are always entries
        if node.is_test or node.kind == NodeKind.TEST:
            entries.append(node)
            continue

        short = bare_name(node.qualified_name)

        # Conventional names
        if short in _CONVENTIONAL_ENTRY_NAMES:
            entries.append(node)
            continue

        # Name prefixes
        if any(short.startswith(p) for p in _ENTRY_PREFIXES):
            entries.append(node)
            continue

        # True roots: no incoming CALLS
        incoming = graph.get_edges_by_target(node.qualified_name)
        has_callers = any(e.kind == EdgeKind.CALLS for e in incoming)
        if not has_callers:
            entries.append(node)

    return entries


class CachedGraphReads:
    """Edge and node reads of a graph that stays fixed while flows are traced.

    Flows overlap heavily: each one re-read the same callees' out-edges
    for its walk and for two criticality factors. On this repository that
    was 282k edge reads for 31k nodes, most of a graph build's flow time.
    The cache lives for one ``trace_flows`` call and is freed with it.
    """

    def __init__(self, graph: GraphStore) -> None:
        """Wrap ``graph``; nothing is read until a lookup asks."""
        self._graph = graph
        self._edges: dict[str, tuple[GraphEdge, ...]] = {}
        self._nodes: dict[str, GraphNode | None] = {}
        self._in_edges: dict[str, tuple[GraphEdge, ...]] = {}

    def get_edges_by_source(self, qualified_name: str) -> tuple[GraphEdge, ...]:
        """Return ``GraphStore.get_edges_by_source``, reading it once.

        A tuple, because every flow in the trace shares the one read.
        """
        if qualified_name not in self._edges:
            self._edges[qualified_name] = tuple(
                self._graph.get_edges_by_source(qualified_name)
            )
        return self._edges[qualified_name]

    def get_node(self, qualified_name: str) -> GraphNode | None:
        """Return ``GraphStore.get_node``, reading it once."""
        if qualified_name not in self._nodes:
            self._nodes[qualified_name] = self._graph.get_node(qualified_name)
        return self._nodes[qualified_name]

    def get_edges_by_target(self, qualified_name: str) -> tuple[GraphEdge, ...]:
        """Return ``GraphStore.get_edges_by_target``, reading it once."""
        if qualified_name not in self._in_edges:
            self._in_edges[qualified_name] = tuple(
                self._graph.get_edges_by_target(qualified_name)
            )
        return self._in_edges[qualified_name]


def is_tested(qualified_name: str, graph: GraphStore | CachedGraphReads) -> bool:
    """Return whether a test covers the node.

    No parser emits ``TESTED_BY`` edges, so a ``CALLS`` edge from a test
    node is the coverage signal. A ``TESTED_BY`` edge still counts, for a
    graph that carries one. A call linked by a bare-name guess does not:
    blast_radius reports those links as unconfirmed, and crediting one
    would lower a node's risk on a link that may not exist.
    """
    if any(
        e.kind == EdgeKind.TESTED_BY for e in graph.get_edges_by_source(qualified_name)
    ):
        return True
    for edge in graph.get_edges_by_target(qualified_name):
        if edge.kind != EdgeKind.CALLS or edge.resolution == Resolution.NAME_GUESS:
            continue
        caller = graph.get_node(edge.source_qn)
        if caller is not None and (caller.is_test or caller.kind == NodeKind.TEST):
            return True
    return False


def trace_flows(
    graph: GraphStore,
    max_depth: int = 15,
) -> list[dict]:
    """Trace execution flows from entry points via BFS on CALLS edges.

    Nothing is stored. ``blast_radius`` scores from the flows the graph
    build stored at full depth, so a shallow query must not replace them.
    """
    entry_points = detect_entry_points(graph)
    flows: list[dict] = []
    reads = CachedGraphReads(graph)

    for entry in entry_points:
        visited: set[str] = set()
        queue: deque[tuple[str, int]] = deque()
        flow_nodes: list[GraphNode] = []
        flow_files: set[str] = set()

        qn = entry.qualified_name
        visited.add(qn)
        queue.append((qn, 0))
        flow_nodes.append(entry)
        flow_files.add(entry.file_path)
        actual_max_depth = 0

        while queue and len(flow_nodes) < _MAX_FLOW_NODES:
            current_qn, depth = queue.popleft()
            actual_max_depth = max(actual_max_depth, depth)
            if depth >= max_depth:
                continue

            # Follow CALLS edges
            for edge in reads.get_edges_by_source(current_qn):
                if edge.kind != EdgeKind.CALLS:
                    continue
                target = edge.target_qn
                if target in visited:
                    continue
                visited.add(target)
                target_node = reads.get_node(target)
                if target_node:
                    flow_nodes.append(target_node)
                    flow_files.add(target_node.file_path)
                    queue.append((target, depth + 1))

        # Only return non-trivial flows
        if len(flow_nodes) >= _MIN_NONTRIVIAL_FLOW_NODES:
            criticality = compute_criticality(flow_nodes, reads, actual_max_depth)
            flows.append(
                {
                    "entry_point": entry.qualified_name,
                    "node_count": len(flow_nodes),
                    "file_count": len(flow_files),
                    "max_depth": actual_max_depth,
                    "criticality": criticality,
                    "node_qns": [n.qualified_name for n in flow_nodes],
                }
            )

    # Sort by criticality descending
    flows.sort(key=lambda f: f["criticality"], reverse=True)
    return flows


def compute_criticality(
    flow_nodes: list[GraphNode],
    graph: GraphStore | CachedGraphReads,
    max_depth: int,
) -> float:
    """Compute criticality score (0.0-1.0) for a flow of ``max_depth`` levels."""
    if not flow_nodes:
        return 0.0

    score = 0.0

    # Factor 1: File spread (weight: 0.30)
    unique_files = len({n.file_path for n in flow_nodes})
    file_spread = min(unique_files / 5, 1.0)
    score += 0.30 * file_spread

    # Factor 2: Security sensitivity (weight: 0.25)
    security_nodes = sum(
        1
        for n in flow_nodes
        if any(kw in n.qualified_name.lower() for kw in SECURITY_KEYWORDS)
    )
    security_factor = min(security_nodes / 3, 1.0)
    score += 0.25 * security_factor

    # Factor 3: External/unresolved calls (weight: 0.20)
    unresolved = 0
    for n in flow_nodes:
        for edge in graph.get_edges_by_source(n.qualified_name):
            if edge.kind == EdgeKind.CALLS:
                target = graph.get_node(edge.target_qn)
                if target is None:
                    unresolved += 1
    external_factor = min(unresolved / 5, 1.0)
    score += 0.20 * external_factor

    # Factor 4: Test coverage gap (weight: 0.15)
    untested = sum(1 for n in flow_nodes if not is_tested(n.qualified_name, graph))
    test_gap = untested / len(flow_nodes)
    score += 0.15 * test_gap

    # Factor 5: Depth (weight: 0.10)
    depth_factor = min(max_depth / 10, 1.0)
    score += 0.10 * depth_factor

    return min(round(score, 4), 1.0)
