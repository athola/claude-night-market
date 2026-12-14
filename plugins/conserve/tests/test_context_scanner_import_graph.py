"""Import-graph edge cases not reached by the scanner's main fixtures.

Covers Go and Rust import extraction, unreadable files, JS relative-import
resolution (extension probing, index files, paths outside the root) and the
blast-radius traversal over diamonds and cycles.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from context_scanner.import_graph import (  # noqa: E402 - sys.path extended above
    blast_radius,
    build_import_graph,
)
from context_scanner.models import ImportGraph  # noqa: E402 - sys.path extended above


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _edges(graph: ImportGraph) -> dict[str, set[str]]:
    return {k: set(v) for k, v in graph.imports.items() if v}


@pytest.mark.unit
def test_go_quoted_import_resolves_to_sibling_go_file(tmp_path: Path) -> None:
    """Main.go depends on util.go.

    GIVEN main.go importing "util" in an import block and a util.go
    WHEN the graph is built
    THEN main.go depends on util.go.
    """
    _write(tmp_path, "main.go", 'package main\n\nimport (\n\t"util"\n)\n')
    _write(tmp_path, "util.go", "package util\n")

    graph = build_import_graph(tmp_path)

    assert _edges(graph) == {"main.go": {"util.go"}}


@pytest.mark.unit
def test_rust_mod_declaration_resolves_to_sibling_rs_file(tmp_path: Path) -> None:
    """Lib.rs depends on helpers.rs.

    GIVEN lib.rs declaring `mod helpers;` and a helpers.rs
    WHEN the graph is built
    THEN lib.rs depends on helpers.rs.
    """
    _write(tmp_path, "lib.rs", "mod helpers;\n")
    _write(tmp_path, "helpers.rs", "pub fn go() {}\n")

    graph = build_import_graph(tmp_path)

    assert _edges(graph) == {"lib.rs": {"helpers.rs"}}


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
@pytest.mark.unit
def test_unreadable_source_file_is_skipped_without_aborting_the_scan(
    tmp_path: Path,
) -> None:
    """The real edge is still found.

    GIVEN a source file with mode 000 beside a real importer
    WHEN the graph is built
    THEN the real edge is still found.
    """
    _write(tmp_path, "app.py", "import helpers\n")
    _write(tmp_path, "helpers.py", "X = 1\n")
    ghost = tmp_path / "ghost.py"
    ghost.write_text("import helpers\n")
    ghost.chmod(0)

    try:
        graph = build_import_graph(tmp_path)
    finally:
        ghost.chmod(0o600)

    assert _edges(graph) == {"app.py": {"helpers.py"}}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("specifier", "expected"),
    [
        ("./util", "util.js"),
        ("./util.js", "util.js"),
        ("./lib", "lib/index.ts"),
        ("./widget", "widget.tsx"),
    ],
)
def test_js_relative_import_probes_extensions_then_index_files(
    tmp_path: Path, specifier: str, expected: str
) -> None:
    """The specifier resolves to the matching file or directory index.

    GIVEN a JS file with a relative import
    WHEN the graph is built
    THEN the specifier resolves to the matching file or directory index.
    """
    _write(tmp_path, "app.js", f"import x from '{specifier}';\n")
    _write(tmp_path, "util.js", "export default 1;\n")
    _write(tmp_path, "lib/index.ts", "export default 2;\n")
    _write(tmp_path, "widget.tsx", "export default 3;\n")

    graph = build_import_graph(tmp_path)

    assert _edges(graph)["app.js"] == {expected}


@pytest.mark.unit
def test_js_relative_import_with_no_matching_file_adds_no_edge(
    tmp_path: Path,
) -> None:
    """No edge is recorded.

    GIVEN a relative import of a file that does not exist
    WHEN the graph is built
    THEN no edge is recorded.
    """
    _write(tmp_path, "app.js", "import x from './missing';\n")

    assert _edges(build_import_graph(tmp_path)) == {}


@pytest.mark.unit
def test_js_relative_import_of_a_file_outside_the_root_adds_no_edge(
    tmp_path: Path,
) -> None:
    """The outside file is ignored.

    GIVEN a relative import that resolves to a real file above the root
    WHEN the graph is built for the inner project
    THEN the outside file is ignored.
    """
    project = tmp_path / "project"
    _write(project, "app.js", "import x from '../shared';\n")
    _write(tmp_path, "shared.js", "export default 1;\n")

    assert _edges(build_import_graph(project)) == {}


@pytest.mark.unit
def test_js_relative_import_of_an_index_outside_the_root_adds_no_edge(
    tmp_path: Path,
) -> None:
    """The outside file is ignored, as it is for plain files.

    GIVEN a relative import resolving to a directory index above the root
    WHEN the graph is built for the inner project
    THEN the outside file is ignored, as it is for plain files.
    """
    project = tmp_path / "project"
    _write(project, "app.js", "import x from '../shared';\n")
    _write(tmp_path, "shared/index.js", "export default 1;\n")

    assert _edges(build_import_graph(project)) == {}


def _graph(edges: list[tuple[str, str]]) -> ImportGraph:
    graph = ImportGraph()
    for source, target in edges:
        graph.add_edge(source, target)
    return graph


@pytest.mark.unit
def test_blast_radius_lists_a_diamond_dependent_once_via_its_first_path() -> None:
    """A and B are direct and C appears once, transitive.

    GIVEN C imports both A and B, and both import T
    WHEN the blast radius of T is computed
    THEN A and B are direct and C appears once, transitive.
    """
    graph = _graph([("a", "t"), ("b", "t"), ("c", "a"), ("c", "b")])

    result = blast_radius(graph, "t")

    assert result.direct == ["a", "b"]
    assert result.transitive == [("c", "a")]


@pytest.mark.unit
def test_blast_radius_terminates_on_an_import_cycle_and_excludes_the_target() -> None:
    """Only A is reported and the walk ends.

    GIVEN T imports A and A imports T
    WHEN the blast radius of T is computed
    THEN only A is reported and the walk ends.
    """
    graph = _graph([("a", "t"), ("t", "a")])

    result = blast_radius(graph, "t")

    assert result.direct == ["a"]
    assert result.transitive == []


@pytest.mark.unit
def test_blast_radius_of_unknown_target_is_empty() -> None:
    """There are no dependents.

    GIVEN a target no file imports
    WHEN the blast radius is computed
    THEN there are no dependents.
    """
    result = blast_radius(_graph([("a", "b")]), "zzz")

    assert result.direct == []
    assert result.transitive == []


class TestDocumentedBlastCommand:
    """Feature: the import-site count bloat-detector documents runs as written.

    remediation-types.md rates REFACTOR and DELETE risk by import sites
    and gives ``python3 <plugin>/scripts/context_scanner ROOT --blast FILE``
    as the way to count them. Run as a directory, the package once failed
    on its relative imports.
    """

    @pytest.mark.unit
    def test_directory_form_counts_importers_from_a_foreign_cwd(
        self, tmp_path: Path
    ) -> None:
        """Scenario: a session in a user's repository counts import sites."""
        project = tmp_path / "project"
        _write(project, "pkg/core.py", "X = 1\n")
        _write(project, "pkg/a.py", "from pkg.core import X\n")
        _write(project, "pkg/b.py", "from . import core\n")
        _write(project, "tools/run.py", "sys.path.insert(0, 'pkg')\nimport core\n")
        before = sorted(p.relative_to(project) for p in project.rglob("*"))
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()

        result = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "context_scanner")]
            + [str(project), "--blast", "pkg/core.py"],
            capture_output=True,
            text=True,
            check=False,
            cwd=elsewhere,
        )

        assert result.returncode == 0, result.stderr
        assert "Direct dependents: 3" in result.stdout
        for importer in ("pkg/a.py", "pkg/b.py", "tools/run.py"):
            assert importer in result.stdout
        after = sorted(p.relative_to(project) for p in project.rglob("*"))
        assert after == before, "the blast count must write nothing into the repo"

    @pytest.mark.unit
    def test_remediation_module_documents_the_command(self) -> None:
        """Scenario: the module a remediator reads names the command."""
        module = (
            SCRIPTS_DIR.parent
            / "skills"
            / "bloat-detector"
            / "modules"
            / "remediation-types.md"
        ).read_text(encoding="utf-8")
        assert '"${CLAUDE_PLUGIN_ROOT}/scripts/context_scanner"' in module
        assert "--blast" in module


@pytest.mark.unit
def test_bare_relative_import_links_each_named_sibling(tmp_path: Path) -> None:
    """Scenario: ``from . import a, b as bee`` makes both siblings imported."""
    _write(tmp_path, "pkg/a.py", "")
    _write(tmp_path, "pkg/b.py", "")
    _write(tmp_path, "pkg/user.py", "from . import a, b as bee\nVALUE = 1\n")
    graph = build_import_graph(tmp_path)
    assert graph.imported_by["pkg/a.py"] == {"pkg/user.py"}
    assert graph.imported_by["pkg/b.py"] == {"pkg/user.py"}


@pytest.mark.unit
def test_a_repeated_file_name_resolves_to_the_importers_own_directory(
    tmp_path: Path,
) -> None:
    """Scenario: two directories each hold a vendored helper of one name.

    The name index keeps the first file it meets, so both importers were
    credited to one copy and the other reported zero dependents.
    """
    _write(tmp_path, "hooks/helper.py", "")
    _write(tmp_path, "hooks/hook.py", "import helper\n")
    _write(tmp_path, "scripts/helper.py", "")
    _write(tmp_path, "scripts/tool.py", "from helper import run\n")
    graph = build_import_graph(tmp_path)
    assert graph.imported_by["hooks/helper.py"] == {"hooks/hook.py"}
    assert graph.imported_by["scripts/helper.py"] == {"scripts/tool.py"}


@pytest.mark.unit
def test_unparenthesized_bare_relative_import_stops_at_the_line_end(
    tmp_path: Path,
) -> None:
    """Scenario: the next line's words are not read as imported names."""
    _write(tmp_path, "pkg/a.py", "")
    _write(tmp_path, "pkg/other.py", "")
    _write(tmp_path, "pkg/user.py", "from . import a\nother = 1\n")
    graph = build_import_graph(tmp_path)
    assert graph.imported_by["pkg/a.py"] == {"pkg/user.py"}
    assert "pkg/other.py" not in graph.imported_by


@pytest.mark.unit
def test_parenthesized_bare_relative_import_spans_lines(tmp_path: Path) -> None:
    """Scenario: a parenthesized name list over several lines links each name."""
    _write(tmp_path, "pkg/a.py", "")
    _write(tmp_path, "pkg/b.py", "")
    _write(tmp_path, "pkg/user.py", "from . import (\n    a,\n    b,\n)\n")
    graph = build_import_graph(tmp_path)
    assert graph.imported_by["pkg/a.py"] == {"pkg/user.py"}
    assert graph.imported_by["pkg/b.py"] == {"pkg/user.py"}
