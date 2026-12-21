"""NetworkX-based graph analysis for palace knowledge graphs.

Loads the SQLite knowledge graph into a NetworkX DiGraph and
runs PageRank, community detection, keystone and bridge
identification, shortest paths, and link prediction.
"""

from __future__ import annotations

import heapq

import networkx as nx  # type: ignore[import-untyped]  # networkx lacks py.typed marker

from memory_palace.knowledge_graph import KnowledgeGraph

#: What the analyzer raises on a graph networkx cannot analyze. Callers
#: catch this rather than importing networkx, which ships no type stubs.
AnalysisError = nx.NetworkXException

_PAGERANK_ALPHA = 0.85
_PAGERANK_MAX_ITER = 100
_PAGERANK_TOL = 1e-6


def _weighted_pagerank(dg: nx.DiGraph) -> dict[str, float]:
    """Weighted PageRank by power iteration, in pure Python.

    ``nx.pagerank`` needs scipy, a ~35 MB dependency that this plugin
    does not declare. These palaces hold hundreds of nodes, not millions,
    so the sparse solver buys nothing. The algorithm and defaults follow
    networkx's reference implementation: out-weights are normalized per
    node, and a node whose out-edges weigh 0 in total, including one with
    no out-edges, spreads its rank evenly.
    """
    n = dg.number_of_nodes()
    out_weight = {
        u: sum(d.get("weight", 1.0) for _, _, d in dg.out_edges(u, data=True))
        for u in dg
    }
    rank = dict.fromkeys(dg, 1.0 / n)
    for _ in range(_PAGERANK_MAX_ITER):
        previous = rank
        dangling = _PAGERANK_ALPHA * sum(previous[u] for u in dg if out_weight[u] == 0)
        base = (1.0 - _PAGERANK_ALPHA) / n + dangling / n
        rank = dict.fromkeys(dg, base)
        for u, v, d in dg.edges(data=True):
            if out_weight[u] == 0:
                continue  # dangling: its rank was spread evenly above
            rank[v] += (
                _PAGERANK_ALPHA * previous[u] * d.get("weight", 1.0) / out_weight[u]
            )
        if sum(abs(rank[u] - previous[u]) for u in dg) < n * _PAGERANK_TOL:
            return rank
    msg = f"pagerank did not converge in {_PAGERANK_MAX_ITER} iterations"
    raise nx.PowerIterationFailedConvergence(_PAGERANK_MAX_ITER, msg)


class PalaceGraphAnalyzer:
    """Analyze palace knowledge graphs using NetworkX algorithms."""

    def __init__(self, graph: KnowledgeGraph) -> None:
        """Initialize analyzer with a knowledge graph."""
        self._kg = graph
        self._nx: nx.DiGraph | None = None

    def build_graph(self) -> nx.DiGraph:
        """Load the knowledge graph into a NetworkX DiGraph."""
        dg = nx.DiGraph()

        entities = self._kg.get_entity_summaries()
        for e in entities:
            dg.add_node(e["entity_id"], entity_type=e["entity_type"], name=e["name"])

        synapses = self._kg.get_synapse_edges()
        for s in synapses:
            # Nothing stops two synapses joining the same pair, and a DiGraph
            # holds one edge per pair. Keep the strongest, not the last read.
            src, tgt = s["source_id"], s["target_id"]
            weight = s["strength"]
            if dg.has_edge(src, tgt):
                weight = max(weight, dg[src][tgt]["weight"])
            dg.add_edge(src, tgt, weight=weight)

        self._nx = dg
        return dg

    def _ensure_graph(self) -> nx.DiGraph:
        if self._nx is None:
            return self.build_graph()
        return self._nx

    def _cost_graph(self) -> nx.DiGraph:
        """Copy the graph with ``inv_weight`` = 1/strength on every edge.

        NetworkX path algorithms read weight as distance. Synapse strength
        is the opposite, so stronger synapses must become cheaper edges.
        """
        weighted = self._ensure_graph().copy()
        for _u, _v, data in weighted.edges(data=True):
            w = data.get("weight", 0.1)
            data["inv_weight"] = 1.0 / max(w, 0.01)
        return weighted

    # ------------------------------------------------------------------
    # PageRank
    # ------------------------------------------------------------------

    def pagerank(self) -> dict[str, float]:
        """Compute PageRank for all entities. Returns normalized scores."""
        dg = self._ensure_graph()
        if len(dg.nodes) == 0:
            return {}
        return _weighted_pagerank(dg)

    # ------------------------------------------------------------------
    # Betweenness Centrality
    # ------------------------------------------------------------------

    def betweenness_centrality(self) -> dict[str, float]:
        """Compute betweenness centrality for all entities."""
        dg = self._ensure_graph()
        if len(dg.nodes) == 0:
            return {}
        result: dict[str, float] = nx.betweenness_centrality(
            self._cost_graph(), weight="inv_weight"
        )
        return result

    # ------------------------------------------------------------------
    # Community Detection
    # ------------------------------------------------------------------

    def detect_communities(self) -> dict[int, set[str]]:
        """Detect communities using greedy modularity on undirected view.

        Returns a dict mapping community ID to set of entity IDs.
        """
        dg = self._ensure_graph()
        if len(dg.nodes) == 0:
            return {}

        ug = dg.to_undirected()
        # Modularity is undefined without edges: greedy_modularity_communities
        # divides by total edge weight and raises ZeroDivisionError. A noded
        # but edgeless graph is a legal state (e.g. entities with no synapses),
        # and so is one whose synapses all have strength 0.0. Treat each node
        # as its own singleton community in both.
        if ug.size(weight="weight") == 0:
            return {idx: {node} for idx, node in enumerate(ug.nodes)}

        communities = nx.community.greedy_modularity_communities(ug, weight="weight")

        result: dict[int, set[str]] = {}
        for idx, comm in enumerate(communities):
            result[idx] = set(comm)
        return result

    # ------------------------------------------------------------------
    # Structural Analysis
    # ------------------------------------------------------------------

    def find_bridges(self) -> list[tuple[str, str]]:
        """Find bridge edges (removal disconnects the graph).

        Works on the undirected view since bridges are defined
        for undirected graphs.
        """
        dg = self._ensure_graph()
        ug = dg.to_undirected()
        return list(nx.bridges(ug))

    def find_keystones(self) -> list[str]:
        """Find articulation points (keystone entities).

        Removal of a keystone disconnects the undirected graph.
        """
        dg = self._ensure_graph()
        ug = dg.to_undirected()
        return list(nx.articulation_points(ug))

    def connected_components(self) -> list[set[str]]:
        """Find connected components in the undirected view."""
        dg = self._ensure_graph()
        ug = dg.to_undirected()
        return [set(c) for c in nx.connected_components(ug)]

    # ------------------------------------------------------------------
    # Shortest Path
    # ------------------------------------------------------------------

    def shortest_path(self, source: str, target: str) -> list[str] | None:
        """Find the shortest weighted path between two entities.

        Uses inverse weight (1/strength) so stronger synapses
        are preferred. Returns None if no path exists.
        """
        dg = self._ensure_graph()
        if source not in dg or target not in dg:
            return None

        try:
            path: list[str] = nx.shortest_path(
                self._cost_graph(), source, target, weight="inv_weight"
            )
            return path
        except nx.NetworkXNoPath:
            return None

    # ------------------------------------------------------------------
    # Link Prediction
    # ------------------------------------------------------------------

    def predict_links(self, top_n: int = 10) -> list[tuple[str, str, float]]:
        """Predict missing links using Adamic-Adar index.

        Returns top_n (source, target, score) tuples for
        non-existing edges, sorted by score descending.
        """
        dg = self._ensure_graph()
        ug = dg.to_undirected()

        min_nodes_for_prediction = 2
        if len(ug.nodes) < min_nodes_for_prediction:
            return []

        candidates = _two_hop_non_edges(ug)
        if not candidates:
            return []

        preds = nx.adamic_adar_index(ug, candidates)
        scored = [(u, v, s) for u, v, s in preds if s > 0]
        return heapq.nlargest(top_n, scored, key=lambda x: x[2])


def _two_hop_non_edges(ug: nx.Graph) -> list[tuple[str, str]]:
    """Return the unlinked pairs that share a neighbor, each once.

    Only these can score above zero under Adamic-Adar, and they number far
    fewer than every non-edge, which is quadratic in nodes. A list, because
    networkx reads a generator once to validate it and then scores nothing.
    """
    order = {node: i for i, node in enumerate(ug.nodes)}
    pairs: set[tuple[str, str]] = set()
    for hub in ug.nodes:
        neighbors = sorted((n for n in ug[hub] if n != hub), key=order.__getitem__)
        for i, u in enumerate(neighbors):
            for v in neighbors[i + 1 :]:
                if not ug.has_edge(u, v):
                    pairs.add((u, v))
    return sorted(pairs, key=lambda pair: (order[pair[0]], order[pair[1]]))
