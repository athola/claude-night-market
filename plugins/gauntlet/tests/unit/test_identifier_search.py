"""Search finds identifiers by the words they are built from.

FTS5's unicode61 tokenizer splits on punctuation, so ``search_fts``
matched snake_case parts but never camelCase or PascalCase parts: a
search for ``store`` could not reach ``GraphStore``.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from gauntlet.graph import GraphStore, identifier_tokens
from gauntlet.models import GraphNode, NodeKind
from gauntlet.search import search

# The FTS DDL gauntlet shipped before name_tokens existed.
_OLD_FTS_SQL = """
CREATE VIRTUAL TABLE nodes_fts USING fts5(
    qualified_name, kind, file_path, language,
    tokenize='porter unicode61'
);
"""


def _node(
    qualified_name: str, kind: NodeKind = NodeKind.FUNCTION, file_path: str = ""
) -> GraphNode:
    return GraphNode(
        kind=kind,
        qualified_name=qualified_name,
        file_path=file_path or qualified_name.split("::", maxsplit=1)[0],
        line_start=1,
        line_end=2,
        language="javascript",
    )


@pytest.fixture()
def store(tmp_path: Path) -> GraphStore:
    s = GraphStore(tmp_path / "g.db")
    if not s._has_fts:
        pytest.skip("FTS5 not available")
    yield s
    s.close()


def _names(results: list[dict[str, object]]) -> list[object]:
    return [r["qualified_name"] for r in results]


class TestIdentifierTokens:
    """name_tokens holds only the words a case or digit split adds."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("qualified_name", "file_path", "expected"),
        [
            ("a.js::loadAchievements", "a.js", "load achievements"),
            ("g.py::GraphStore", "g.py", "graph store"),
            ("s.py::HTTPServer.handleGET", "s.py", "http server handle get"),
            ("v.py::parseV2Header", "v.py", "parse v 2 header"),
            ("m.py::snake_case_name", "m.py", ""),
            ("src/GraphStore.java", "src/GraphStore.java", "graph store"),
        ],
    )
    def test_emits_only_words_a_case_or_digit_split_produces(
        self, qualified_name: str, file_path: str, expected: str
    ) -> None:
        assert identifier_tokens(qualified_name, file_path) == expected


class TestCamelCaseParts:
    """A word inside a camelCase or PascalCase name finds that name."""

    @pytest.mark.unit
    def test_lowercase_word_finds_pascal_case_class(self, store: GraphStore) -> None:
        store.store_file("g.py", [_node("g.py::GraphStore", NodeKind.CLASS)], [])
        assert "g.py::GraphStore" in _names(search(store, "store"))

    @pytest.mark.unit
    def test_leading_word_finds_camel_case_function(self, store: GraphStore) -> None:
        store.store_file("a.js", [_node("a.js::loadAchievements")], [])
        assert "a.js::loadAchievements" in _names(search(store, "load"))

    @pytest.mark.unit
    def test_rebuild_indexes_parts_too(self, store: GraphStore) -> None:
        store.upsert_node(_node("a.js::unlockAchievement"))
        store.rebuild_fts()
        assert "a.js::unlockAchievement" in _names(search(store, "unlock"))

    @pytest.mark.unit
    def test_exact_identifier_still_ranks_first(self, store: GraphStore) -> None:
        store.store_file(
            "g.py",
            [
                _node("g.py::GraphStore", NodeKind.CLASS),
                _node("g.py::graph_store_factory"),
            ],
            [],
        )
        assert _names(search(store, "GraphStore"))[0] == "g.py::GraphStore"

    @pytest.mark.unit
    def test_exact_class_outranks_long_name_containing_it(
        self, store: GraphStore
    ) -> None:
        """A snake_case word must not be indexed twice and outscore the class."""
        store.store_file("g.py", [_node("g.py::GraphStore", NodeKind.CLASS)], [])
        store.store_file(
            "t.py",
            [_node("t.py::TestReview.test_empty_when_graphstore_missing")],
            [],
        )
        assert _names(search(store, "GraphStore"))[0] == "g.py::GraphStore"


class TestKindFilterSeesEveryMatch:
    """The kind filter applies before the row limit, not after it."""

    @pytest.mark.unit
    def test_class_found_behind_many_function_matches(self, store: GraphStore) -> None:
        """The kind filter ran after the row cut, so 60 functions hid the class."""
        functions = [_node(f"graph.py::graph_helper_{i}") for i in range(60)]
        target = _node("other.py::GraphStore", NodeKind.CLASS)
        store.store_file("graph.py", functions, [])
        store.store_file("other.py", [target], [])
        results = search(store, "graph", kind="Class", limit=10)
        assert _names(results) == ["other.py::GraphStore"]


class TestOldIndexIsUpgraded:
    """Opening a graph repairs an FTS index that cannot answer part searches."""

    @pytest.mark.unit
    def test_four_column_index_is_rebuilt_on_open(self, tmp_path: Path) -> None:
        db = tmp_path / "old.db"
        with GraphStore(db) as s:
            if not s._has_fts:
                pytest.skip("FTS5 not available")
            s.upsert_node(_node("a.js::loadAchievements"))
            s._conn.execute("DROP TABLE nodes_fts")
            s._conn.executescript(_OLD_FTS_SQL)
            s._conn.commit()
        with GraphStore(db) as reopened:
            assert "a.js::loadAchievements" in _names(search(reopened, "load"))

    @pytest.mark.unit
    def test_empty_index_over_existing_nodes_is_rebuilt_on_open(
        self, tmp_path: Path
    ) -> None:
        db = tmp_path / "empty.db"
        with GraphStore(db) as s:
            if not s._has_fts:
                pytest.skip("FTS5 not available")
            s.upsert_node(_node("a.js::loadAchievements"))
            s._conn.execute("DELETE FROM nodes_fts")
            s._conn.commit()
        with GraphStore(db) as reopened:
            assert "a.js::loadAchievements" in _names(search(reopened, "load"))

    @pytest.mark.unit
    def test_rows_an_older_writer_left_without_tokens_are_rebuilt_on_open(
        self, tmp_path: Path
    ) -> None:
        """An older gauntlet inserts four columns into the upgraded table."""
        db = tmp_path / "mixed.db"
        with GraphStore(db) as s:
            if not s._has_fts:
                pytest.skip("FTS5 not available")
            s.upsert_node(_node("a.js::loadAchievements"))
            s._conn.execute("DELETE FROM nodes_fts")
            s._conn.execute(
                "INSERT INTO nodes_fts (qualified_name, kind, file_path, language)"
                " VALUES ('a.js::loadAchievements', 'Function', 'a.js', 'javascript')"
            )
            s._conn.commit()
        with GraphStore(db) as reopened:
            assert "a.js::loadAchievements" in _names(search(reopened, "load"))


class TestRebuildIsAtomic:
    """A rebuild either replaces the index whole or leaves it as it was."""

    @pytest.mark.unit
    def test_the_nodes_are_read_inside_the_rebuild_transaction(
        self, store: GraphStore
    ) -> None:
        """Read before BEGIN IMMEDIATE, a node another process committed in
        between was missing from the rebuilt index, which then passed the
        health check.
        """
        store.store_file("a.js", [_node("a.js::loadAchievements")], [])
        statements: list[str] = []
        store._conn.set_trace_callback(statements.append)
        try:
            store.rebuild_fts()
        finally:
            store._conn.set_trace_callback(None)

        begin = statements.index("BEGIN IMMEDIATE")
        read = next(i for i, s in enumerate(statements) if "FROM nodes" in s)
        assert begin < read

    @pytest.mark.unit
    def test_insert_failure_after_the_drop_keeps_the_previous_index(
        self, store: GraphStore, tmp_path: Path
    ) -> None:
        """The fault lands after DROP TABLE, where only the transaction helps.

        The previous index is read back through a fresh connection. The rollback
        runs inside ``rebuild_fts`` while the fault-injecting authorizer is
        still installed, so FTS5 re-prepares its statements for the restored
        table under the deny rule and the faulted connection keeps them
        (seen on SQLite 3.50). That is the injector's doing, and no
        authorizer exists outside this test.
        """
        store.store_file("a.js", [_node("a.js::loadAchievements")], [])
        store.store_file("b.js", [_node("b.js::saveAchievements")], [])

        def _deny_index_inserts(action: int, table: object, *_: object) -> int:
            if action == sqlite3.SQLITE_INSERT and table == "nodes_fts":
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        store._conn.set_authorizer(_deny_index_inserts)
        with pytest.raises(sqlite3.DatabaseError):
            store.rebuild_fts()
        store._conn.set_authorizer(None)
        # A plain connection, because opening a GraphStore may rebuild a
        # short index and would hide a rebuild that failed to roll back.
        raw = sqlite3.connect(tmp_path / "g.db")
        try:
            indexed = {
                row[0] for row in raw.execute("SELECT qualified_name FROM nodes_fts")
            }
        finally:
            raw.close()
        assert indexed == {"a.js::loadAchievements", "b.js::saveAchievements"}
