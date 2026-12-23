"""Tests for graph_build.py and graph_query.py CLI scripts."""

from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter")

import graph_build  # noqa: E402 - after the tree_sitter skip guard
import graph_query  # noqa: E402 - after the tree_sitter skip guard

from gauntlet.graph import GraphStore  # noqa: E402 - after the tree_sitter skip guard

_SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"


class TestGraphBuildScript:
    """
    Feature: Graph build CLI

    As a developer
    I want a CLI to build the code graph
    So that skills and agents can query it
    """

    @pytest.mark.unit
    def test_build_creates_graph_db(self, tmp_path: Path) -> None:
        """
        Scenario: Full build creates graph.db
        Given a directory with a Python file
        When I run graph_build.py
        Then .gauntlet/graph.db is created and report is valid JSON
        """
        (tmp_path / "hello.py").write_text("def greet():\n    pass\n")
        result = subprocess.run(
            [sys.executable, str(_SCRIPTS_DIR / "graph_build.py"), str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
        report = json.loads(result.stdout)
        assert report["build_type"] == "full"
        assert report["files_parsed"] >= 1
        assert (tmp_path / ".gauntlet" / "graph.db").exists()

    @pytest.mark.unit
    def test_build_invalid_dir_fails(self, tmp_path: Path) -> None:
        """
        Scenario: Non-existent directory fails gracefully
        Given a path that doesn't exist
        When I run graph_build.py
        Then exit code is 1 and error JSON is returned
        """
        result = subprocess.run(
            [sys.executable, str(_SCRIPTS_DIR / "graph_build.py"), "/nonexistent"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 1
        output = json.loads(result.stdout)
        assert "error" in output


class TestGraphQueryScript:
    """
    Feature: Graph query CLI

    As a skill or agent
    I want a CLI to query the graph
    So that I can get structured JSON results
    """

    @pytest.mark.unit
    def test_status_action(self, tmp_path: Path) -> None:
        """
        Scenario: Status action returns graph metadata
        Given a built graph
        When I query with --action status
        Then node and edge counts are returned
        """
        # Build first
        (tmp_path / "app.py").write_text("def main():\n    pass\n")
        subprocess.run(
            [sys.executable, str(_SCRIPTS_DIR / "graph_build.py"), str(tmp_path)],
            capture_output=True,
            timeout=30,
        )
        db = str(tmp_path / ".gauntlet" / "graph.db")
        result = subprocess.run(
            [
                sys.executable,
                str(_SCRIPTS_DIR / "graph_query.py"),
                "--action",
                "status",
                "--db",
                db,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0, result.stderr
        status = json.loads(result.stdout)
        assert "node_count" in status
        assert status["node_count"] > 0

    @pytest.mark.unit
    def test_search_action(self, tmp_path: Path) -> None:
        """
        Scenario: Search finds matching nodes
        Given a graph with a function named 'main'
        When I search for 'main'
        Then results include it
        """
        (tmp_path / "app.py").write_text("def main():\n    pass\n")
        subprocess.run(
            [sys.executable, str(_SCRIPTS_DIR / "graph_build.py"), str(tmp_path)],
            capture_output=True,
            timeout=30,
        )
        db = str(tmp_path / ".gauntlet" / "graph.db")
        result = subprocess.run(
            [
                sys.executable,
                str(_SCRIPTS_DIR / "graph_query.py"),
                "--action",
                "search",
                "--query",
                "main",
                "--db",
                db,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        assert data["count"] >= 1

    @pytest.mark.unit
    def test_missing_db_fails(self) -> None:
        """
        Scenario: Query without graph.db fails gracefully
        Given no graph.db exists
        When I query
        Then error JSON is returned
        """
        result = subprocess.run(
            [
                sys.executable,
                str(_SCRIPTS_DIR / "graph_query.py"),
                "--action",
                "status",
                "--db",
                "/nonexistent/graph.db",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 1
        assert "graph.db not found" in json.loads(result.stdout)["error"]


class TestGraphQueryInProcess:
    """
    Feature: graph_query argument routing and database discovery

    The subprocess tests above prove the happy paths end to end but are
    invisible to coverage. These run the same functions in process.
    """

    @pytest.mark.unit
    def test_search_without_query_returns_error(self, tmp_path: Path) -> None:
        graph = GraphStore(tmp_path / "graph.db")
        try:
            args = argparse.Namespace(action="search", query=None)
            assert graph_query._dispatch(args, graph) == {
                "error": "--query required for search action"
            }
        finally:
            graph.close()

    @pytest.mark.unit
    def test_unknown_action_returns_error(self, tmp_path: Path) -> None:
        graph = GraphStore(tmp_path / "graph.db")
        try:
            args = argparse.Namespace(action="bogus")
            assert graph_query._dispatch(args, graph) == {
                "error": "unknown action: bogus"
            }
        finally:
            graph.close()

    @pytest.mark.unit
    def test_main_exits_nonzero_when_the_query_reports_an_error(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A shell caller checking $? must see a failed query as a failure."""
        db = tmp_path / "graph.db"
        GraphStore(db).close()
        monkeypatch.setattr(
            sys, "argv", ["graph_query.py", "--action", "search", "--db", str(db)]
        )
        with pytest.raises(SystemExit) as exited:
            graph_query.main()
        assert exited.value.code == 1
        assert "--query required" in json.loads(capsys.readouterr().out)["error"]

    @pytest.mark.unit
    def test_find_db_walks_up_to_an_ancestor_gauntlet_dir(self, tmp_path: Path) -> None:
        db = tmp_path / ".gauntlet" / "graph.db"
        db.parent.mkdir()
        db.touch()
        nested = tmp_path / "a" / "b"
        nested.mkdir(parents=True)
        assert graph_query._find_db(str(nested)) == db

    @pytest.mark.unit
    def test_find_db_returns_none_without_a_gauntlet_dir(self, tmp_path: Path) -> None:
        assert graph_query._find_db(str(tmp_path)) is None

    @pytest.mark.unit
    def test_dispatch_impact_scores_with_the_weights_it_is_given(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        Scenario: the impact action runs blast-radius analysis
        Given a graph and a diff with no changed ranges
        When _dispatch handles action=impact with custom weights
        Then the empty-change report comes back and the weights reach analysis
        """
        seen: dict[str, object] = {}
        real_analyze = graph_query.analyze_changes

        def spy(graph, base_ref="HEAD", weights=None):
            seen["base_ref"] = base_ref
            seen["weights"] = weights
            return real_analyze(graph, base_ref=base_ref, weights=weights)

        monkeypatch.setattr(graph_query, "analyze_changes", spy)
        monkeypatch.setattr(
            "gauntlet.blast_radius.parse_git_diff_ranges", lambda *a, **k: {}
        )
        graph = GraphStore(tmp_path / "graph.db")
        try:
            args = argparse.Namespace(action="impact", base_ref="origin/main")
            report = graph_query._dispatch(args, graph, weights={"test_gap": 0.9})
        finally:
            graph.close()

        assert seen == {"base_ref": "origin/main", "weights": {"test_gap": 0.9}}
        assert report["overall_risk"] == "none"

    @pytest.mark.unit
    def test_main_loads_risk_weights_from_the_graphs_gauntlet_dir(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """
        Scenario: main reads config.json beside graph.db
        Given a .gauntlet dir whose config.json overrides one risk weight
        When main runs the impact action against that graph.db
        Then analysis receives the override merged over the defaults
        """
        gauntlet_dir = tmp_path / ".gauntlet"
        gauntlet_dir.mkdir()
        db = gauntlet_dir / "graph.db"
        GraphStore(db).close()
        (gauntlet_dir / "config.json").write_text(
            json.dumps({"risk_weights": {"test_gap": 0.5}})
        )
        seen: dict[str, object] = {}
        real_analyze = graph_query.analyze_changes

        def spy(graph, base_ref="HEAD", weights=None):
            seen["weights"] = weights
            return real_analyze(graph, base_ref=base_ref, weights=weights)

        monkeypatch.setattr(graph_query, "analyze_changes", spy)
        monkeypatch.setattr(
            "gauntlet.blast_radius.parse_git_diff_ranges", lambda *a, **k: {}
        )
        monkeypatch.setattr(
            sys, "argv", ["graph_query.py", "--action", "impact", "--db", str(db)]
        )

        graph_query.main()

        assert seen["weights"]["test_gap"] == 0.5
        assert seen["weights"]["security"] == 0.20
        assert json.loads(capsys.readouterr().out)["overall_risk"] == "none"


class TestABuildOfNothingIsNotAGreenBuild:
    """Feature: an empty graph is an error, not a report.

    A missing tree-sitter parser or a tree with no parseable sources
    produced a full report with ``nodes_created: 0`` and exit 0, and
    every downstream search then read ``count: 0`` as "not in the
    codebase". The Exit Criterion in graph-build's SKILL.md ("values are
    non-zero for non-empty codebases") had nothing enforcing it.
    """

    @pytest.mark.unit
    def test_full_build_with_no_sources_exits_nonzero(self, tmp_path: Path) -> None:
        (tmp_path / "notes.txt").write_text("nothing parseable here\n")
        result = subprocess.run(
            [sys.executable, str(_SCRIPTS_DIR / "graph_build.py"), str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode != 0
        report = json.loads(result.stdout)
        assert "error" in report
        assert report["nodes_created"] == 0

    @pytest.mark.unit
    def test_a_known_symbol_is_indexed_and_found(self, tmp_path: Path) -> None:
        """
        Given one file with a distinctively named class and function
        When the graph is built
        Then nodes were created, which is the control a search may cite
        """
        (tmp_path / "known_symbol.py").write_text(
            "class PlantedCanaryRecord:\n    pass\n\n\ndef planted_canary_probe():\n    return PlantedCanaryRecord()\n"
        )
        result = subprocess.run(
            [sys.executable, str(_SCRIPTS_DIR / "graph_build.py"), str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["nodes_created"] >= 2


class TestGraphBuildStoresFlows:
    """
    Feature: A build persists the execution flows it traces

    blast_radius scores a node partly by the stored flows it appears in.
    A build that never stored any left that term at zero for every node.
    """

    @pytest.mark.unit
    def test_full_build_reports_and_stores_flows(self, tmp_path: Path) -> None:
        """
        Given a module whose entry point calls two levels deep
        When I run graph_build.py
        Then the report counts at least one stored flow
        And the flows table holds that many rows
        """
        (tmp_path / "chain.py").write_text(
            "def leaf():\n    return 1\n\n\n"
            "def middle():\n    return leaf()\n\n\n"
            "def entry():\n    return middle()\n"
        )
        result = subprocess.run(
            [sys.executable, str(_SCRIPTS_DIR / "graph_build.py"), str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
        report = json.loads(result.stdout)
        assert report["flows_stored"] >= 1

        conn = sqlite3.connect(tmp_path / ".gauntlet" / "graph.db")
        try:
            stored = conn.execute("SELECT COUNT(*) FROM flows").fetchone()[0]
        finally:
            conn.close()
        assert stored == report["flows_stored"]

    @pytest.mark.unit
    def test_incremental_build_refreshes_flows(self, tmp_path: Path) -> None:
        """
        Given a built graph
        When I run an incremental update
        Then the report still carries a flows_stored count
        """
        (tmp_path / "chain.py").write_text(
            "def leaf():\n    return 1\n\n\ndef entry():\n    return leaf()\n"
        )
        subprocess.run(
            ["git", "init", "-q", str(tmp_path)], capture_output=True, check=True
        )
        # A commit gives the incremental diff a HEAD to read. Without one the
        # diff fails, the update is an error, and the script now exits 2.
        git = ["git", "-C", str(tmp_path), "-c", "user.email=t@t", "-c", "user.name=t"]
        subprocess.run([*git, "add", "chain.py"], capture_output=True, check=True)
        subprocess.run([*git, "commit", "-qm", "init"], capture_output=True, check=True)
        subprocess.run(
            [sys.executable, str(_SCRIPTS_DIR / "graph_build.py"), str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        result = subprocess.run(
            [
                sys.executable,
                str(_SCRIPTS_DIR / "graph_build.py"),
                str(tmp_path),
                "--incremental",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
        assert "flows_stored" in json.loads(result.stdout)

    @pytest.mark.unit
    def test_incremental_on_an_unstamped_graph_builds_in_full(
        self, tmp_path: Path
    ) -> None:
        """A graph built before the stamp existed diffed HEAD on a clean tree,
        reported no changes, and stamped nothing, on every run.
        """
        git = ["git", "-C", str(tmp_path), "-c", "user.email=t@t", "-c", "user.name=t"]
        subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
        (tmp_path / "m.py").write_text("def f():\n    return 1\n")
        subprocess.run([*git, "add", "m.py"], check=True)
        subprocess.run([*git, "commit", "-qm", "f"], check=True)
        build = [sys.executable, str(_SCRIPTS_DIR / "graph_build.py"), str(tmp_path)]
        subprocess.run(build, capture_output=True, timeout=30, check=True)
        db = tmp_path / ".gauntlet" / "graph.db"
        with sqlite3.connect(db) as conn:
            conn.execute("DELETE FROM metadata WHERE key = 'last_build_commit'")
        (tmp_path / "m.py").write_text(
            "def f():\n    return 1\n\n\ndef g():\n    return 2\n"
        )
        subprocess.run([*git, "commit", "-qam", "g"], check=True)

        result = subprocess.run(
            [*build, "--incremental"], capture_output=True, text=True, timeout=30
        )

        assert result.returncode == 0, result.stderr
        with sqlite3.connect(db) as conn:
            names = {row[0] for row in conn.execute("SELECT qualified_name FROM nodes")}
            stamp = conn.execute(
                "SELECT value FROM metadata WHERE key = 'last_build_commit'"
            ).fetchall()
        assert any(name.endswith("m.py::g") for name in names)
        assert stamp


class TestBuildStoresFlows:
    """The build is the only writer of the flows blast radius scores from."""

    @pytest.mark.unit
    def test_a_flows_query_leaves_the_stored_flows_unchanged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        """
        Given a built graph with a call chain deeper than the query's default
        When graph_query runs --action flows with no --depth
        Then the stored flows are the ones the build wrote
        """
        (tmp_path / "chain.py").write_text(
            "def f5():\n    return 1\n\n\n"
            + "\n\n".join(
                f"def f{n}():\n    return f{n + 1}()\n" for n in range(4, -1, -1)
            )
        )
        monkeypatch.setattr(sys, "argv", ["graph_build.py", str(tmp_path)])
        graph_build.main()
        db = tmp_path / ".gauntlet" / "graph.db"

        def members() -> list[tuple]:
            with sqlite3.connect(db) as conn:
                return sorted(conn.execute("SELECT node_qn FROM flow_members"))

        built = members()
        assert len(built) == 6
        monkeypatch.setattr(
            sys, "argv", ["graph_query.py", "--action", "flows", "--db", str(db)]
        )
        graph_query.main()
        capsys.readouterr()
        assert members() == built

    @pytest.mark.unit
    def test_a_full_build_writes_the_flows_table_once(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        """
        Given a module with a traceable call chain
        When graph_build.main runs in process
        Then store_flows is called exactly once
        """
        (tmp_path / "chain.py").write_text(
            "def leaf():\n    return 1\n\n\n"
            "def middle():\n    return leaf()\n\n\n"
            "def entry():\n    return middle()\n"
        )
        calls: list[int] = []
        real = GraphStore.store_flows

        def counting(self: GraphStore, flows: list) -> None:
            calls.append(len(flows))
            real(self, flows)

        monkeypatch.setattr(GraphStore, "store_flows", counting)
        monkeypatch.setattr(sys, "argv", ["graph_build.py", str(tmp_path)])
        graph_build.main()
        report = json.loads(capsys.readouterr().out)
        assert len(calls) == 1
        assert calls[0] == report["flows_stored"]
