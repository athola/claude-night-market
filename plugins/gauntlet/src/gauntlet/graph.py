"""SQLite-backed code knowledge graph with BFS traversal and FTS5 search.

Inherits connection management, WAL mode, FTS5 fallback, and context
manager protocol from ``leyline.sqlite_graph_base.SqliteGraphBase``.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
from collections import deque
from typing import Any

from gauntlet.models import EdgeKind, GraphEdge, GraphNode, NodeKind, Resolution

try:
    from leyline.sqlite_graph_base import SqliteGraphBase
except ImportError:  # pragma: no cover -- standalone fallback
    from gauntlet._vendored_leyline_sqlite_graph_base import SqliteGraphBase


_log = logging.getLogger(__name__)

_MAX_BFS_NODES = 10_000

# ---------------------------------------------------------------------------
# Schema DDL
# ---------------------------------------------------------------------------

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    qualified_name TEXT UNIQUE NOT NULL,
    file_path TEXT NOT NULL,
    line_start INTEGER NOT NULL,
    line_end INTEGER NOT NULL,
    language TEXT DEFAULT '',
    parent_name TEXT DEFAULT '',
    params TEXT DEFAULT '',
    return_type TEXT DEFAULT '',
    modifiers TEXT DEFAULT '',
    is_test INTEGER DEFAULT 0,
    file_hash TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_nodes_file ON nodes(file_path);
CREATE INDEX IF NOT EXISTS idx_nodes_kind ON nodes(kind);
CREATE INDEX IF NOT EXISTS idx_nodes_qn ON nodes(qualified_name);

CREATE TABLE IF NOT EXISTS edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    source_qn TEXT NOT NULL,
    target_qn TEXT NOT NULL,
    file_path TEXT DEFAULT '',
    line INTEGER DEFAULT 0,
    resolution TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_edges_src ON edges(source_qn);
CREATE INDEX IF NOT EXISTS idx_edges_tgt ON edges(target_qn);
CREATE INDEX IF NOT EXISTS idx_edges_kind ON edges(kind);
CREATE INDEX IF NOT EXISTS idx_edges_file ON edges(file_path);
CREATE INDEX IF NOT EXISTS idx_edges_kind_src_tgt ON edges(kind, source_qn, target_qn);

CREATE TABLE IF NOT EXISTS flows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_point TEXT NOT NULL,
    node_count INTEGER DEFAULT 0,
    file_count INTEGER DEFAULT 0,
    max_depth INTEGER DEFAULT 0,
    criticality REAL DEFAULT 0.0
);

CREATE TABLE IF NOT EXISTS flow_members (
    flow_id INTEGER REFERENCES flows(id) ON DELETE CASCADE,
    node_qn TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_fm_flow ON flow_members(flow_id);
CREATE INDEX IF NOT EXISTS idx_fm_node ON flow_members(node_qn);

CREATE TABLE IF NOT EXISTS communities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT DEFAULT '',
    cohesion REAL DEFAULT 0.0
);

CREATE TABLE IF NOT EXISTS community_members (
    community_id INTEGER REFERENCES communities(id) ON DELETE CASCADE,
    node_qn TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cm_comm ON community_members(community_id);
CREATE INDEX IF NOT EXISTS idx_cm_node ON community_members(node_qn);

CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

# BM25 weights in column order. name_tokens holds words that are already
# part of a longer identifier, so a match there lifts recall but ranks
# below a match on the name itself.
# Rank by BM25, with name_tokens (the last column) weighted at 0.2. The
# queries are constants rather than built around a shared fragment, so no
# SQL text is assembled at run time.
_FTS_SEARCH_SQL = """SELECT qualified_name,
       bm25(nodes_fts, 1.0, 1.0, 1.0, 1.0, 0.2) AS rank
  FROM nodes_fts
 WHERE nodes_fts MATCH ?
 ORDER BY rank
 LIMIT ?"""

_FTS_SEARCH_BY_KIND_SQL = """SELECT qualified_name,
       bm25(nodes_fts, 1.0, 1.0, 1.0, 1.0, 0.2) AS rank
  FROM nodes_fts
 WHERE nodes_fts MATCH ? AND kind = ?
 ORDER BY rank
 LIMIT ?"""

# One JSON array parameter in place of a "?" per name, so the statement
# text is the same for every batch.
_NODES_BY_NAME_SQL = (
    "SELECT * FROM nodes WHERE qualified_name IN (SELECT value FROM json_each(?))"
)

_FTS_CREATE_SQL = """
CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
    qualified_name,
    kind,
    file_path,
    language,
    name_tokens,
    tokenize='porter unicode61'
);
"""


def bare_name(qualified_name: str) -> str:
    """Return the short name: the part after the last ``::`` and the last ``.``.

    ``pkg/mod.py::Class.method`` gives ``method``; a name with neither
    separator comes back unchanged.
    """
    return qualified_name.rsplit("::", 1)[-1].rsplit(".", 1)[-1]


def _module_stem(file_path: str) -> str:
    """Return the module name a file is imported as (``pkg/__init__.py`` is ``pkg``)."""
    parts = file_path.replace("\\", "/").split("/")
    base = parts[-1].rsplit(".", 1)[0]
    return parts[-2] if base == "__init__" and len(parts) > 1 else base


def _plugin_of(file_path: str) -> str:
    """Name in the first ``plugins/<name>/`` path segment, '' when absent.

    Works on relative and absolute paths alike.
    """
    parts = file_path.replace("\\", "/").split("/")
    for index, part in enumerate(parts[:-2]):
        if part == "plugins":
            return parts[index + 1]
    return ""


def _parent(qualified_name: str) -> str | None:
    """Enclosing class or function of a definition, None at module level."""
    path, _, name = qualified_name.rpartition("::")
    owner, dot, _ = name.rpartition(".")
    return f"{path}::{owner}" if dot else None


def _pick_call_target(
    receiver: str,
    candidates: list[tuple[str, str]],
    edge_file: str,
    classes: set[str],
) -> tuple[str, Resolution] | None:
    """Choose the definition a call reaches, or None when it is ambiguous.

    Returns ``(qualified_name, resolution)``. A scope rule or a module
    qualifier that singles out one definition is ``exact``. An object
    receiver of unknown type reaches a method only by its bare name, so
    that pick is a ``name_guess``.

    A bare call prefers a unique definition in the calling file, then a
    unique one anywhere (a ``name_guess`` when it sits in another plugin
    than the caller's), then a unique one in the caller's own plugin
    (a ``name_guess``, since vendored copies share a name), and never
    reaches a class method: a method needs a receiver. ``self.x`` and
    ``cls.x`` reach a class method in the calling file, never a
    module-level function.
    ``mod.x`` reaches a module-level ``x`` in the file imported as ``mod``,
    so ``os.walk`` never matches a ``walk`` defined in the repository. Any
    other receiver is an object whose type is unknown: it can reach a class
    method with a unique name, never a module-level or nested function.
    """
    if not receiver:
        free = [(qn, fp) for qn, fp in candidates if _parent(qn) not in classes]
        local = [qn for qn, fp in free if fp == edge_file]
        if len(local) == 1:
            return local[0], Resolution.EXACT
        plugin = _plugin_of(edge_file)
        if len(free) == 1:
            # Plugins are separate install units. A unique name in another
            # plugin is reachable only if the caller imports that plugin,
            # which nothing here checks.
            target_plugin = _plugin_of(free[0][1])
            crosses = bool(plugin) and target_plugin != plugin
            return free[0][0], Resolution.NAME_GUESS if crosses else Resolution.EXACT
        # Vendored copies of one module share a name across plugins; only
        # the caller's own plugin copy is a candidate, and it is a name
        # match rather than an import-confirmed link.
        own = [qn for qn, fp in free if plugin and _plugin_of(fp) == plugin]
        return (own[0], Resolution.NAME_GUESS) if len(own) == 1 else None
    if receiver in ("self", "cls"):
        local = [
            qn for qn, fp in candidates if fp == edge_file and _parent(qn) in classes
        ]
        return (local[0], Resolution.EXACT) if len(local) == 1 else None
    stem = receiver.rsplit(".", 1)[-1]
    module_level = [
        qn for qn, fp in candidates if _module_stem(fp) == stem and _parent(qn) is None
    ]
    methods = [qn for qn, _ in candidates if _parent(qn) in classes]
    if len(module_level) == 1:
        # A receiver named like a module may be a local object instead; with
        # a same-named method also in the graph, the pick is a guess.
        return module_level[0], Resolution.NAME_GUESS if methods else Resolution.EXACT
    return (methods[0], Resolution.NAME_GUESS) if len(methods) == 1 else None


# Run once per resolved call during a build: it needs an index that seeks
# on both endpoints, or it scans every CALLS edge each time.
_DUPLICATE_CALL_SQL = "SELECT id, resolution FROM edges WHERE kind = ? AND source_qn = ? AND target_qn = ?"


class GraphStore(SqliteGraphBase):
    """Persistent code knowledge graph backed by SQLite."""

    _schema_sql = _SCHEMA_SQL
    _fts_create_sql = _FTS_CREATE_SQL

    def _init_schema(self) -> None:
        """Create the schema, then add columns a pre-existing database lacks.

        ``CREATE TABLE IF NOT EXISTS`` skips a table that already exists, so
        a graph built by an older version never gets new columns from the
        DDL alone, and incremental updates reopen exactly such graphs.
        """
        super()._init_schema()
        columns = {row[1] for row in self._conn.execute("PRAGMA table_info(edges)")}
        if "resolution" not in columns:
            try:
                self._conn.execute(
                    "ALTER TABLE edges ADD COLUMN resolution TEXT DEFAULT ''"
                )
            except sqlite3.OperationalError as exc:
                # Another process upgrading the same graph added it between
                # the read above and this ALTER.
                if "duplicate column" not in str(exc):
                    raise
            self._conn.commit()
        if self._has_fts and self._fts_needs_rebuild():
            self.rebuild_fts()

    def _fts_needs_rebuild(self) -> bool:
        """Whether the FTS table cannot answer a search for an identifier part.

        That is an index built before ``name_tokens`` existed, rows an older
        gauntlet wrote without it, or an empty index over a populated graph,
        which answers nothing at all. Each is rebuilt rather than searched.
        """
        columns = {row[1] for row in self._conn.execute("PRAGMA table_info(nodes_fts)")}
        if "name_tokens" not in columns:
            return True
        has_nodes = self._conn.execute("SELECT 1 FROM nodes LIMIT 1").fetchone()
        has_entries = self._conn.execute("SELECT 1 FROM nodes_fts LIMIT 1").fetchone()
        if has_nodes and not has_entries:
            return True
        # A gauntlet older than name_tokens names four columns in its
        # incremental insert, so its rows land here with a NULL fifth. This
        # scans the index (about 50 ms at 200k nodes). A rowid watermark
        # would scan only new rows, but an older gauntlet that deletes the
        # top row and inserts again reuses that rowid, below the watermark.
        untokenized = self._conn.execute(
            "SELECT 1 FROM nodes_fts WHERE name_tokens IS NULL LIMIT 1"
        ).fetchone()
        return untokenized is not None

    # ------------------------------------------------------------------
    # Node CRUD
    # ------------------------------------------------------------------

    def upsert_node(self, node: GraphNode) -> None:
        """Insert or update a single node."""
        self._conn.execute(
            """INSERT INTO nodes
               (kind, qualified_name, file_path, line_start, line_end,
                language, parent_name, params, return_type, modifiers,
                is_test, file_hash)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(qualified_name) DO UPDATE SET
                 kind=excluded.kind,
                 file_path=excluded.file_path,
                 line_start=excluded.line_start,
                 line_end=excluded.line_end,
                 language=excluded.language,
                 parent_name=excluded.parent_name,
                 params=excluded.params,
                 return_type=excluded.return_type,
                 modifiers=excluded.modifiers,
                 is_test=excluded.is_test,
                 file_hash=excluded.file_hash""",
            (
                str(node.kind),
                node.qualified_name,
                node.file_path,
                node.line_start,
                node.line_end,
                node.language,
                node.parent_name,
                node.params_json(),
                node.return_type,
                node.modifiers_json(),
                int(node.is_test),
                node.file_hash,
            ),
        )
        self._conn.commit()

    def get_node(self, qualified_name: str) -> GraphNode | None:
        """Fetch a single node by qualified name."""
        row = self._conn.execute(
            "SELECT * FROM nodes WHERE qualified_name = ?",
            (qualified_name,),
        ).fetchone()
        return self._row_to_node(row) if row else None

    def get_nodes_in_file(self, file_path: str) -> list[GraphNode]:
        """Fetch all nodes in a file."""
        rows = self._conn.execute(
            "SELECT * FROM nodes WHERE file_path = ?",
            (file_path,),
        ).fetchall()
        return [self._row_to_node(r) for r in rows]

    def get_all_nodes(self) -> list[GraphNode]:
        """Fetch all nodes."""
        rows = self._conn.execute("SELECT * FROM nodes").fetchall()
        return [self._row_to_node(r) for r in rows]

    def get_file_paths(self) -> set[str]:
        """Every file path that has stored nodes, without loading the nodes."""
        return {
            path
            for (path,) in self._conn.execute("SELECT DISTINCT file_path FROM nodes")
        }

    def delete_files(self, file_paths: list[str]) -> None:
        """Delete the nodes and edges of every listed file in one transaction."""
        with self._conn:
            for path in file_paths:
                self._delete_fts_rows(path)
                self._conn.execute("DELETE FROM nodes WHERE file_path = ?", (path,))
                self._conn.execute("DELETE FROM edges WHERE file_path = ?", (path,))

    def _delete_fts_rows(self, file_path: str) -> None:
        """Remove a file's search rows, when this database has an FTS index."""
        if self._has_fts:
            self._delete_fts_rows_unchecked(file_path)

    def _delete_fts_rows_unchecked(self, file_path: str) -> None:
        """Remove a file's search rows through the FTS index.

        An equality filter on an FTS5 column reads every row, which made a
        build cost files times nodes. A column phrase MATCH is an index
        lookup, and the equality on the same row then drops the phrase's
        superset hits (``a/b.py`` also matches ``x/a/b.py``). A path with no
        word characters gives an empty phrase, so it keeps the exact scan.
        """
        if not any(ch.isalnum() for ch in file_path):
            self._conn.execute(
                "DELETE FROM nodes_fts WHERE file_path = ?", (file_path,)
            )
            return
        phrase = 'file_path : "' + file_path.replace('"', '""') + '"'
        self._conn.execute(
            "DELETE FROM nodes_fts WHERE nodes_fts MATCH ? AND file_path = ?",
            (phrase, file_path),
        )

    def node_count(self) -> int:
        """Return total node count."""
        row = self._conn.execute("SELECT COUNT(*) FROM nodes").fetchone()
        return row[0] if row else 0

    def delete_nodes_in_file(self, file_path: str) -> int:
        """Delete all nodes for a file. Returns count deleted."""
        self._delete_fts_rows(file_path)
        cur = self._conn.execute("DELETE FROM nodes WHERE file_path = ?", (file_path,))
        self._conn.commit()
        return int(cur.rowcount)

    # ------------------------------------------------------------------
    # Edge CRUD
    # ------------------------------------------------------------------

    def upsert_edge(self, edge: GraphEdge) -> None:
        """Insert an edge, skipping duplicates."""
        self._conn.execute(
            """INSERT INTO edges
               (kind, source_qn, target_qn, file_path, line, resolution)
               SELECT ?, ?, ?, ?, ?, ?
               WHERE NOT EXISTS (
                 SELECT 1 FROM edges
                 WHERE kind = ? AND source_qn = ? AND target_qn = ?
               )""",
            (
                str(edge.kind),
                edge.source_qn,
                edge.target_qn,
                edge.file_path,
                edge.line,
                str(edge.resolution),
                str(edge.kind),
                edge.source_qn,
                edge.target_qn,
            ),
        )
        self._conn.commit()

    def resolve_call_targets(self) -> int:
        """Point CALLS edges at the node that defines their callee.

        The parser records a callee by the name written at the call site.
        Everything that walks CALLS edges (flows, communities, blast
        radius) looks the target up by qualified name, so an unresolved
        edge is invisible to all of them. A bare name that exactly one
        definition matches, preferring a definition in the calling file,
        is rewritten to that definition. Calls into the standard library
        or a dependency stay bare and count as external.

        One pass over the nodes builds the name index; the edges are then
        resolved in memory, because a plugin-wide graph has tens of
        thousands of stdlib calls and a table scan per edge does not end.

        Returns the number of edges rewritten.
        """
        by_bare: dict[str, list[tuple[str, str]]] = {}
        for qualified_name, file_path in self._conn.execute(
            "SELECT qualified_name, file_path FROM nodes WHERE kind != ?",
            (str(NodeKind.FILE),),
        ):
            bare = bare_name(qualified_name)
            by_bare.setdefault(bare, []).append((qualified_name, file_path))

        unresolved = self._conn.execute(
            """SELECT e.id, e.source_qn, e.target_qn, e.file_path FROM edges e
               WHERE e.kind = ?
                 AND NOT EXISTS (
                   SELECT 1 FROM nodes n WHERE n.qualified_name = e.target_qn
                 )""",
            (str(EdgeKind.CALLS),),
        ).fetchall()

        classes = {
            qn
            for (qn,) in self._conn.execute(
                "SELECT qualified_name FROM nodes WHERE kind = ?",
                (str(NodeKind.CLASS),),
            )
        }

        resolved = 0
        with self._conn:
            for edge_id, source_qn, target, edge_file in unresolved:
                receiver, _, name = target.rpartition(".")
                pick = _pick_call_target(
                    receiver, by_bare.get(name, []), edge_file, classes
                )
                if pick is None:
                    continue
                chosen, resolution = pick
                duplicate = self._conn.execute(
                    _DUPLICATE_CALL_SQL, (str(EdgeKind.CALLS), source_qn, chosen)
                ).fetchone()
                if duplicate:
                    # Collapsing keeps the stronger label, whichever call
                    # came first. Only a guess is upgraded: an unlabelled
                    # survivor already named the target outright.
                    if (
                        duplicate[1] == str(Resolution.NAME_GUESS)
                        and resolution is Resolution.EXACT
                    ):
                        self._conn.execute(
                            "UPDATE edges SET resolution = ? WHERE id = ?",
                            (str(resolution), duplicate[0]),
                        )
                    self._conn.execute("DELETE FROM edges WHERE id = ?", (edge_id,))
                else:
                    self._conn.execute(
                        "UPDATE edges SET target_qn = ?, resolution = ? WHERE id = ?",
                        (chosen, str(resolution), edge_id),
                    )
                resolved += 1
        return resolved

    def get_edges_by_source(self, qualified_name: str) -> list[GraphEdge]:
        """Fetch all outgoing edges from a node."""
        rows = self._conn.execute(
            "SELECT * FROM edges WHERE source_qn = ?",
            (qualified_name,),
        ).fetchall()
        return [self._row_to_edge(r) for r in rows]

    def get_edges_by_target(self, qualified_name: str) -> list[GraphEdge]:
        """Fetch all incoming edges to a node."""
        rows = self._conn.execute(
            "SELECT * FROM edges WHERE target_qn = ?",
            (qualified_name,),
        ).fetchall()
        return [self._row_to_edge(r) for r in rows]

    def get_all_edges(self) -> list[GraphEdge]:
        """Fetch all edges."""
        rows = self._conn.execute("SELECT * FROM edges").fetchall()
        return [self._row_to_edge(r) for r in rows]

    def edge_count(self) -> int:
        """Return total edge count."""
        row = self._conn.execute("SELECT COUNT(*) FROM edges").fetchone()
        return row[0] if row else 0

    def delete_edges_in_file(self, file_path: str) -> int:
        """Delete all edges originating from a file."""
        cur = self._conn.execute("DELETE FROM edges WHERE file_path = ?", (file_path,))
        self._conn.commit()
        return int(cur.rowcount)

    # ------------------------------------------------------------------
    # Atomic file storage
    # ------------------------------------------------------------------

    def store_file(
        self,
        file_path: str,
        nodes: list[GraphNode],
        edges: list[GraphEdge],
    ) -> None:
        """Atomically replace all nodes/edges for a file.

        Maintains the FTS index incrementally: stale entries are removed
        before the node delete and new entries are inserted after the
        batch insert.  If the FTS virtual table does not exist the
        inserts are silently skipped.
        """
        with self._conn:
            # Remove stale FTS entries before deleting nodes
            try:
                self._delete_fts_rows_unchecked(file_path)
            except sqlite3.OperationalError:
                pass  # FTS unavailable
            self._conn.execute("DELETE FROM nodes WHERE file_path = ?", (file_path,))
            self._conn.execute("DELETE FROM edges WHERE file_path = ?", (file_path,))
            self._batch_insert_nodes(nodes)
            self._batch_insert_edges(edges)
            # Update FTS index incrementally for the new nodes
            for i, node in enumerate(nodes):
                try:
                    self._conn.execute(
                        "INSERT INTO nodes_fts"
                        "(qualified_name, kind, file_path, language, name_tokens)"
                        " VALUES (?, ?, ?, ?, ?)",
                        (
                            node.qualified_name,
                            str(node.kind),
                            node.file_path,
                            node.language,
                            identifier_tokens(node.qualified_name, node.file_path),
                        ),
                    )
                except sqlite3.OperationalError:
                    if i == 0:
                        break  # FTS table likely missing, skip all
                    continue  # Individual entry failed, keep going

    def _batch_insert_nodes(self, nodes: list[GraphNode]) -> None:
        for i in range(0, len(nodes), self._batch_size):
            batch = nodes[i : i + self._batch_size]
            self._conn.executemany(
                """INSERT OR REPLACE INTO nodes
                   (kind, qualified_name, file_path, line_start, line_end,
                    language, parent_name, params, return_type, modifiers,
                    is_test, file_hash)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        str(n.kind),
                        n.qualified_name,
                        n.file_path,
                        n.line_start,
                        n.line_end,
                        n.language,
                        n.parent_name,
                        n.params_json(),
                        n.return_type,
                        n.modifiers_json(),
                        int(n.is_test),
                        n.file_hash,
                    )
                    for n in batch
                ],
            )

    def _batch_insert_edges(self, edges: list[GraphEdge]) -> None:
        for i in range(0, len(edges), self._batch_size):
            batch = edges[i : i + self._batch_size]
            self._conn.executemany(
                """INSERT INTO edges
                   (kind, source_qn, target_qn, file_path, line, resolution)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (
                        str(e.kind),
                        e.source_qn,
                        e.target_qn,
                        e.file_path,
                        e.line,
                        str(e.resolution),
                    )
                    for e in batch
                ],
            )

    # ------------------------------------------------------------------
    # BFS impact radius
    # ------------------------------------------------------------------

    def impact_radius(
        self,
        changed_files: list[str],
        depth: int = 2,
    ) -> list[GraphNode]:
        """BFS from nodes in changed files to find affected nodes."""
        seed_nodes = []
        for fp in changed_files:
            seed_nodes.extend(self.get_nodes_in_file(fp))

        visited: set[str] = set()
        queue: deque[tuple[str, int]] = deque()

        for node in seed_nodes:
            qn = node.qualified_name
            if qn not in visited:
                visited.add(qn)
                queue.append((qn, 0))

        while queue and len(visited) < _MAX_BFS_NODES:
            current_qn, current_depth = queue.popleft()
            if current_depth >= depth:
                continue

            # What this node calls, then what depends on it.
            neighbors = [e.target_qn for e in self.get_edges_by_source(current_qn)]
            neighbors += [e.source_qn for e in self.get_edges_by_target(current_qn)]
            for neighbor in neighbors:
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, current_depth + 1))

        visited_list = list(visited)
        result: list[GraphNode] = []
        for i in range(0, len(visited_list), self._batch_size):
            chunk = visited_list[i : i + self._batch_size]
            batch_rows = self._conn.execute(
                _NODES_BY_NAME_SQL, (json.dumps(chunk),)
            ).fetchall()
            result.extend(self._row_to_node(r) for r in batch_rows)
        return result

    # ------------------------------------------------------------------
    # FTS5 search
    # ------------------------------------------------------------------

    def rebuild_fts(self) -> int:
        """Drop and rebuild the FTS5 index in one transaction.

        Returns the indexed count, or 0 when FTS5 is unavailable. A rebuild
        that fails part way rolls back to the previous index: a half-built
        table would pass ``_fts_needs_rebuild`` and silently miss nodes.
        """
        if self._conn.in_transaction:
            self._conn.commit()
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            # Read under the write lock: a node another process commits
            # between this read and the drop would be missing from the index.
            rows = self._conn.execute(
                "SELECT qualified_name, kind, file_path, language FROM nodes"
            ).fetchall()
            entries = [
                (r[0], r[1], r[2], r[3], identifier_tokens(r[0], r[2])) for r in rows
            ]
            self._conn.execute("DROP TABLE IF EXISTS nodes_fts")
            try:
                self._conn.execute(_FTS_CREATE_SQL)
            except sqlite3.OperationalError:
                self._conn.rollback()
                return 0
            for i in range(0, len(entries), self._batch_size):
                self._conn.executemany(
                    "INSERT INTO nodes_fts "
                    "(qualified_name, kind, file_path, language, name_tokens) "
                    "VALUES (?, ?, ?, ?, ?)",
                    entries[i : i + self._batch_size],
                )
        except BaseException:
            self._conn.rollback()
            raise
        self._conn.commit()
        return len(rows)

    def search_fts(
        self,
        query: str,
        kind: str | None = None,
        limit: int = 20,
    ) -> list[GraphNode]:
        """Search nodes via FTS5 with BM25 ranking."""
        sanitized = _fts_match_expression(query)
        if not sanitized:
            return []

        # The kind filter belongs in the query: applied after LIMIT, it
        # returned nothing whenever other kinds filled the window first.
        try:
            if kind:
                rows = self._conn.execute(
                    _FTS_SEARCH_BY_KIND_SQL, (sanitized, kind, limit * 3)
                ).fetchall()
            else:
                rows = self._conn.execute(
                    _FTS_SEARCH_SQL, (sanitized, limit * 3)
                ).fetchall()
        except sqlite3.OperationalError:
            return self._fallback_like_search(query, kind, limit)

        qns = [row[0] for row in rows]
        if not qns:
            return []
        node_map: dict[str, GraphNode] = {}
        for i in range(0, len(qns), self._batch_size):
            chunk = qns[i : i + self._batch_size]
            batch_rows = self._conn.execute(
                _NODES_BY_NAME_SQL, (json.dumps(chunk),)
            ).fetchall()
            for r in batch_rows:
                resolved = self._row_to_node(r)
                node_map[resolved.qualified_name] = resolved
        results = []
        for row in rows:
            node = node_map.get(row[0])
            if node and (kind is None or str(node.kind) == kind):
                results.append(node)
                if len(results) >= limit:
                    break
        return results

    def _fallback_like_search(
        self,
        query: str,
        kind: str | None = None,
        limit: int = 20,
    ) -> list[GraphNode]:
        """LIKE-based fallback when FTS5 fails."""
        pattern = _like_pattern(query)
        if kind:
            rows = self._conn.execute(
                "SELECT * FROM nodes WHERE qualified_name LIKE ? ESCAPE '\\' "
                "AND kind = ? LIMIT ?",
                (pattern, kind, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM nodes WHERE qualified_name LIKE ? ESCAPE '\\' LIMIT ?",
                (pattern, limit),
            ).fetchall()
        return [self._row_to_node(r) for r in rows]

    # ------------------------------------------------------------------
    # Metadata
    # ------------------------------------------------------------------

    def get_metadata(self, key: str) -> str | None:
        """Get a metadata value."""
        row = self._conn.execute(
            "SELECT value FROM metadata WHERE key = ?", (key,)
        ).fetchone()
        return row[0] if row else None

    def set_metadata(self, key: str, value: str) -> None:
        """Set a metadata value."""
        self._conn.execute(
            "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
            (key, value),
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # Flow storage
    # ------------------------------------------------------------------

    def store_flows(self, flows: list[dict[str, Any]]) -> None:
        """Replace all stored flows."""
        with self._conn:
            self._conn.execute("DELETE FROM flow_members")
            self._conn.execute("DELETE FROM flows")
            for flow in flows:
                cur = self._conn.execute(
                    """INSERT INTO flows
                       (entry_point, node_count, file_count,
                        max_depth, criticality)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        flow["entry_point"],
                        flow["node_count"],
                        flow["file_count"],
                        flow["max_depth"],
                        flow["criticality"],
                    ),
                )
                flow_id = cur.lastrowid
                for qn in flow.get("node_qns", []):
                    self._conn.execute(
                        "INSERT INTO flow_members (flow_id, node_qn) VALUES (?, ?)",
                        (flow_id, qn),
                    )

    def get_flows_containing(self, qualified_name: str) -> list[dict[str, Any]]:
        """Get flows that contain a given node."""
        rows = self._conn.execute(
            """SELECT f.* FROM flows f
               JOIN flow_members fm ON f.id = fm.flow_id
               WHERE fm.node_qn = ?""",
            (qualified_name,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Community storage
    # ------------------------------------------------------------------

    def store_communities(self, communities: list[dict[str, Any]]) -> None:
        """Replace all stored communities."""
        with self._conn:
            self._conn.execute("DELETE FROM community_members")
            self._conn.execute("DELETE FROM communities")
            for comm in communities:
                cur = self._conn.execute(
                    "INSERT INTO communities (name, cohesion) VALUES (?, ?)",
                    (comm.get("name", ""), comm.get("cohesion", 0.0)),
                )
                comm_id = cur.lastrowid
                for qn in comm.get("node_qns", []):
                    self._conn.execute(
                        "INSERT INTO community_members (community_id, node_qn) "
                        "VALUES (?, ?)",
                        (comm_id, qn),
                    )

    def get_community_for_node(self, qualified_name: str) -> int | None:
        """Get the community ID for a node, or None."""
        row = self._conn.execute(
            "SELECT community_id FROM community_members WHERE node_qn = ?",
            (qualified_name,),
        ).fetchone()
        return row[0] if row else None

    # ------------------------------------------------------------------
    # Row conversion helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_node(row: sqlite3.Row) -> GraphNode:
        params_raw = row["params"]
        params = json.loads(params_raw) if params_raw else {}
        mods_raw = row["modifiers"]
        modifiers = json.loads(mods_raw) if mods_raw else []

        return GraphNode(
            kind=NodeKind(row["kind"]),
            qualified_name=row["qualified_name"],
            file_path=row["file_path"],
            line_start=row["line_start"],
            line_end=row["line_end"],
            language=row["language"] or "",
            parent_name=row["parent_name"] or "",
            params=params,
            return_type=row["return_type"] or "",
            modifiers=modifiers,
            is_test=bool(row["is_test"]),
            file_hash=row["file_hash"] or "",
        )

    @staticmethod
    def _row_to_edge(row: sqlite3.Row) -> GraphEdge:
        return GraphEdge(
            kind=EdgeKind(row["kind"]),
            source_qn=row["source_qn"],
            target_qn=row["target_qn"],
            file_path=row["file_path"] or "",
            line=row["line"] or 0,
            resolution=Resolution.from_stored(row["resolution"]),
        )


_FTS_SPECIAL_RE = re.compile(r'[+\-*()"]+')
_FTS_TOKEN_RE = re.compile(r"\w+")


_ALNUM_RUN_RE = re.compile(r"[A-Za-z0-9]+")
_IDENTIFIER_WORD_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def identifier_tokens(qualified_name: str, file_path: str) -> str:
    """Words an identifier is built from, lowercased and space-joined.

    unicode61 splits ``snake_case`` on its own but keeps ``GraphStore`` as
    one token, so a search for ``store`` never reached it. The symbol part
    of ``qualified_name`` and the file stem are split on case changes and
    digits for the ``name_tokens`` column. Only words such a split
    produces are kept.
    """
    symbol = qualified_name.split("::", 1)[1] if "::" in qualified_name else ""
    stem = file_path.rsplit("/", 1)[-1].split(".", 1)[0]
    words: list[str] = []
    for run in _ALNUM_RUN_RE.findall(f"{symbol} {stem}"):
        parts = _IDENTIFIER_WORD_RE.findall(run)
        # A run that does not split is already a token of qualified_name.
        # Indexing it again would double its weight against the class
        # whose name it repeats.
        if len(parts) > 1:
            words.extend(part.lower() for part in parts)
    return " ".join(words)


def _sanitize_fts_query(query: str) -> str:
    """Replace FTS5 operator characters with spaces and normalise whitespace."""
    return " ".join(_FTS_SPECIAL_RE.sub(" ", query).split())


def _fts_match_expression(query: str) -> str:
    """Quote every word of *query*, so FTS5 reads it as terms, not syntax.

    Stripping operator characters left ``:``, ``^``, ``.`` and the bare
    words AND, OR, NOT and NEAR, each of which FTS5 parses as syntax. A
    quoted token is always a literal term, and space-separated terms are
    an implicit AND, which is what an unquoted plain query meant.
    """
    return " ".join(f'"{token}"' for token in _FTS_TOKEN_RE.findall(query))


def _like_pattern(query: str) -> str:
    r"""Return a LIKE pattern matching *query* as a literal substring.

    Pairs with ``ESCAPE '\'``, so ``%`` and ``_`` in a name match only
    themselves.
    """
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
