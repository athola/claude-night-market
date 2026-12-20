"""Tests for the skill_graph module.

Feature: Skill Graph Audit
    As a marketplace maintainer
    I want to inspect Skill() references across plugins
    So that I can detect hubs, orchestrators, isolates, and federations
    without manually maintaining docs/quality-gates.md.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

# Add scripts to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

from skill_graph import (  # noqa: E402 - import after sys.path mutation
    KNOWN_EXTERNAL_PLUGINS,
    VALID_ROLES,
    SkillGraph,
    SkillNode,
    _git_added_at,
    _is_placeholder,
    build_graph,
    classify_by_role,
    classify_dangling_refs,
    detect_isolates,
    detect_uncalled_libraries,
    detect_unearned_utilities,
    extract_skill_references,
    generate_report,
    main,
    rank_hubs,
    rank_orchestrators,
)


class TestExtractSkillReferences:
    """Feature: Parse Skill() invocation references from skill markdown."""

    @pytest.mark.unit
    def test_extracts_qualified_reference(self, tmp_path: Path) -> None:
        """Scenario: Skill() with plugin:skill form is captured."""
        f = tmp_path / "SKILL.md"
        f.write_text(
            textwrap.dedent("""\
            ---
            name: example
            description: Example skill
            ---
            Use `Skill(scribe:slop-detector)` after writing prose.
            """)
        )

        refs = extract_skill_references(f)
        assert refs == {("scribe", "slop-detector")}

    @pytest.mark.unit
    def test_extracts_multiple_references(self, tmp_path: Path) -> None:
        """Scenario: Multiple references on different lines."""
        f = tmp_path / "SKILL.md"
        f.write_text(
            textwrap.dedent("""\
            ---
            name: orchestrator
            description: Orchestrator
            ---
            Run `Skill(imbue:proof-of-work)` to enforce evidence.
            Then `Skill(imbue:scope-guard)` for additive bias.
            And `Skill(scribe:slop-detector)` for prose hygiene.
            """)
        )

        refs = extract_skill_references(f)
        assert refs == {
            ("imbue", "proof-of-work"),
            ("imbue", "scope-guard"),
            ("scribe", "slop-detector"),
        }

    @pytest.mark.unit
    def test_ignores_unqualified_skill_calls(self, tmp_path: Path) -> None:
        """Scenario: Skill(name) without plugin: prefix is not counted as cross-plugin."""
        f = tmp_path / "SKILL.md"
        f.write_text(
            textwrap.dedent("""\
            ---
            name: example
            description: Example
            ---
            Use `Skill(some-name)` ambiguously.
            """)
        )

        refs = extract_skill_references(f)
        # Unqualified refs return None plugin component
        assert refs == {(None, "some-name")}

    @pytest.mark.unit
    def test_dedupes_within_file(self, tmp_path: Path) -> None:
        """Scenario: Same reference appearing multiple times counted once."""
        f = tmp_path / "SKILL.md"
        f.write_text(
            textwrap.dedent("""\
            ---
            name: example
            description: Example
            ---
            First `Skill(imbue:scope-guard)`.
            Second `Skill(imbue:scope-guard)` again.
            """)
        )

        refs = extract_skill_references(f)
        assert refs == {("imbue", "scope-guard")}


class TestFrontmatterDependencies:
    """Feature: Frontmatter `dependencies:` and `modules:` arrays count as
    skill references.

    Background: The 2026-04-25 orphan audit had a measurement bug: it only
    saw inline `Skill(plugin:name)` calls and missed skills loaded via
    frontmatter dependency arrays. This produced ~85 false-positive orphans.
    The taxonomy in docs/skill-integration-guide.md formalises the entry
    paths a skill can have. The audit must recognise all of them.
    """

    @pytest.mark.unit
    def test_qualified_dependency_creates_edge(self, tmp_path: Path) -> None:
        """Scenario: `dependencies: [tome:code-search]` is an edge to that skill."""
        (tmp_path / "plugins" / "tome" / "skills" / "research").mkdir(parents=True)
        (tmp_path / "plugins" / "tome" / "skills" / "research" / "SKILL.md").write_text(
            textwrap.dedent("""\
                ---
                name: research
                description: Multi-source research.
                dependencies:
                  - tome:code-search
                  - tome:discourse
                ---
                Body without inline Skill() calls.
                """)
        )
        (tmp_path / "plugins" / "tome" / "skills" / "code-search").mkdir(parents=True)
        (
            tmp_path / "plugins" / "tome" / "skills" / "code-search" / "SKILL.md"
        ).write_text("---\nname: code-search\ndescription: x\n---\nbody")
        (tmp_path / "plugins" / "tome" / "skills" / "discourse").mkdir(parents=True)
        (
            tmp_path / "plugins" / "tome" / "skills" / "discourse" / "SKILL.md"
        ).write_text("---\nname: discourse\ndescription: x\n---\nbody")

        graph = build_graph(tmp_path / "plugins")

        assert ("tome:research", "tome:code-search") in graph.edges
        assert ("tome:research", "tome:discourse") in graph.edges

    @pytest.mark.unit
    def test_bare_dependency_resolves_to_same_plugin(self, tmp_path: Path) -> None:
        """Scenario: `dependencies: [hexagonal]` in archetypes resolves to
        archetypes:hexagonal. The architecture-paradigms hub uses bare-name
        deps for sibling paradigm skills.
        """
        (
            tmp_path / "plugins" / "archetypes" / "skills" / "architecture-paradigms"
        ).mkdir(parents=True)
        (
            tmp_path
            / "plugins"
            / "archetypes"
            / "skills"
            / "architecture-paradigms"
            / "SKILL.md"
        ).write_text(
            textwrap.dedent("""\
                ---
                name: architecture-paradigms
                description: Paradigm router.
                dependencies:
                  - architecture-paradigm-hexagonal
                  - architecture-paradigm-microservices
                ---
                Body.
                """)
        )
        (
            tmp_path
            / "plugins"
            / "archetypes"
            / "skills"
            / "architecture-paradigm-hexagonal"
        ).mkdir(parents=True)
        (
            tmp_path
            / "plugins"
            / "archetypes"
            / "skills"
            / "architecture-paradigm-hexagonal"
            / "SKILL.md"
        ).write_text(
            "---\nname: architecture-paradigm-hexagonal\ndescription: x\n---\nbody"
        )
        (
            tmp_path
            / "plugins"
            / "archetypes"
            / "skills"
            / "architecture-paradigm-microservices"
        ).mkdir(parents=True)
        (
            tmp_path
            / "plugins"
            / "archetypes"
            / "skills"
            / "architecture-paradigm-microservices"
            / "SKILL.md"
        ).write_text(
            "---\nname: architecture-paradigm-microservices\ndescription: x\n---\nbody"
        )

        graph = build_graph(tmp_path / "plugins")

        assert (
            "archetypes:architecture-paradigms",
            "archetypes:architecture-paradigm-hexagonal",
        ) in graph.edges
        assert (
            "archetypes:architecture-paradigms",
            "archetypes:architecture-paradigm-microservices",
        ) in graph.edges

    @pytest.mark.unit
    def test_bare_names_in_modules_array_treated_as_local_files(
        self, tmp_path: Path
    ) -> None:
        """Scenario: `modules: [tdd-methodology]` is a local module file
        basename (resolves to ``modules/tdd-methodology.md``), NOT a
        same-plugin skill reference.

        This distinguishes `modules:` (composition of one skill from
        local files) from `dependencies:` (sibling skill loads). Without
        this distinction, the audit produces hundreds of false-positive
        dangling-bug findings against module-heavy skills like
        abstract:skill-authoring.
        """
        (tmp_path / "plugins" / "abstract" / "skills" / "skill-authoring").mkdir(
            parents=True
        )
        (
            tmp_path
            / "plugins"
            / "abstract"
            / "skills"
            / "skill-authoring"
            / "SKILL.md"
        ).write_text(
            textwrap.dedent("""\
                ---
                name: skill-authoring
                description: Skill authoring guide.
                modules:
                  - tdd-methodology
                  - persuasion-principles
                ---
                Body.
                """)
        )

        graph = build_graph(tmp_path / "plugins")

        # Bare names in modules: must NOT produce phantom edges.
        assert (
            "abstract:skill-authoring",
            "abstract:tdd-methodology",
        ) not in graph.edges
        assert (
            "abstract:skill-authoring",
            "abstract:persuasion-principles",
        ) not in graph.edges

    @pytest.mark.unit
    def test_qualified_entry_in_modules_still_creates_edge(
        self, tmp_path: Path
    ) -> None:
        """Scenario: `modules: [other-plugin:helper]` is a fully-qualified
        cross-plugin reference and SHOULD produce an edge.

        The bare-name suppression only applies to ambiguous entries. An
        explicit `plugin:name` form is unambiguous and authoritative.
        """
        (tmp_path / "plugins" / "src" / "skills" / "main").mkdir(parents=True)
        (tmp_path / "plugins" / "src" / "skills" / "main" / "SKILL.md").write_text(
            textwrap.dedent("""\
                ---
                name: main
                description: x
                modules:
                  - other:helper
                ---
                Body.
                """)
        )
        (tmp_path / "plugins" / "other" / "skills" / "helper").mkdir(parents=True)
        (tmp_path / "plugins" / "other" / "skills" / "helper" / "SKILL.md").write_text(
            "---\nname: helper\ndescription: x\n---\nbody"
        )

        graph = build_graph(tmp_path / "plugins")
        assert ("src:main", "other:helper") in graph.edges

    @pytest.mark.unit
    def test_modules_array_with_local_paths_is_ignored(self, tmp_path: Path) -> None:
        """Scenario: `modules: [modules/usage.md]` is a local file, not a
        skill reference. It must NOT produce an edge to a phantom
        `<plugin>:modules/usage.md` node.
        """
        (tmp_path / "plugins" / "abstract" / "skills" / "skill-graph-audit").mkdir(
            parents=True
        )
        (
            tmp_path
            / "plugins"
            / "abstract"
            / "skills"
            / "skill-graph-audit"
            / "SKILL.md"
        ).write_text(
            textwrap.dedent("""\
                ---
                name: skill-graph-audit
                description: Map Skill refs.
                modules:
                  - modules/usage.md
                  - modules/interpretation.md
                ---
                Body.
                """)
        )

        graph = build_graph(tmp_path / "plugins")

        # No phantom edges to file-path entries.
        for _src, dst in graph.edges:
            assert "/" not in dst, f"file path leaked into edges: {dst}"
            assert not dst.endswith(".md"), f"file path leaked into edges: {dst}"

    @pytest.mark.unit
    def test_dep_to_unknown_plugin_classified_external(self, tmp_path: Path) -> None:
        """Scenario: Frontmatter dep to a known-external plugin is treated
        the same as an inline Skill() ref to that plugin, which is the
        expected, external case.
        """
        (tmp_path / "plugins" / "src" / "skills" / "main").mkdir(parents=True)
        (tmp_path / "plugins" / "src" / "skills" / "main" / "SKILL.md").write_text(
            textwrap.dedent("""\
                ---
                name: main
                description: x
                dependencies:
                  - superpowers:brainstorming
                ---
                Body.
                """)
        )

        graph = build_graph(tmp_path / "plugins")
        result = classify_dangling_refs(graph)

        assert ("src:main", "superpowers:brainstorming") in result["external"]
        assert result["bugs"] == []

    @pytest.mark.unit
    def test_orchestrates_declares_an_edge(self, tmp_path: Path) -> None:
        """Scenario: A hub that lists its steps under ``orchestrates:``
        produces the same inbound edge a ``dependencies:`` entry would.

        Both fields declare "this skill loads that one"; only the verb
        differs. Reading one and not the other leaves every skill a hub
        drives looking uncalled, which is a false orphan signal.
        """
        root = tmp_path / "plugins"
        (root / "src" / "skills" / "hub").mkdir(parents=True)
        (root / "src" / "skills" / "hub" / "SKILL.md").write_text(
            textwrap.dedent("""\
                ---
                name: hub
                description: x
                orchestrates:
                  - src:step
                ---
                Body.
                """)
        )
        (root / "src" / "skills" / "step").mkdir(parents=True)
        (root / "src" / "skills" / "step" / "SKILL.md").write_text(
            textwrap.dedent("""\
                ---
                name: step
                description: x
                role: library
                ---
                Body.
                """)
        )

        graph = build_graph(root)

        assert "src:hub" in graph.inbound.get("src:step", set())
        assert detect_uncalled_libraries(graph) == []


class TestBuildGraph:
    """Feature: Build directed graph from skill files in a marketplace tree."""

    @pytest.mark.unit
    def test_builds_nodes_for_each_skill(self, tmp_path: Path) -> None:
        """Scenario: Each SKILL.md becomes a node keyed by plugin:skill."""
        (tmp_path / "plugins" / "imbue" / "skills" / "scope-guard").mkdir(parents=True)
        (tmp_path / "plugins" / "scribe" / "skills" / "slop-detector").mkdir(
            parents=True
        )
        (
            tmp_path / "plugins" / "imbue" / "skills" / "scope-guard" / "SKILL.md"
        ).write_text("---\nname: scope-guard\ndescription: x\n---\nbody")
        (
            tmp_path / "plugins" / "scribe" / "skills" / "slop-detector" / "SKILL.md"
        ).write_text("---\nname: slop-detector\ndescription: x\n---\nbody")

        graph = build_graph(tmp_path / "plugins")
        assert "imbue:scope-guard" in graph.nodes
        assert "scribe:slop-detector" in graph.nodes
        assert graph.nodes["imbue:scope-guard"].plugin == "imbue"
        assert graph.nodes["imbue:scope-guard"].name == "scope-guard"

    @pytest.mark.unit
    def test_excludes_non_skill_markdown_at_other_depths(self, tmp_path: Path) -> None:
        """Scenario: Only files at plugins/<plugin>/skills/<name>/SKILL.md
        become nodes. Modular siblings, docs examples, and SKILL.md files at
        other depths must be ignored so the graph reflects real skills, not
        ancillary markdown that happens to share the SKILL.md filename or
        live near a skill.
        """
        skill_dir = tmp_path / "plugins" / "imbue" / "skills" / "scope-guard"
        skill_dir.mkdir(parents=True)
        # Real skill: should appear.
        (skill_dir / "SKILL.md").write_text(
            "---\nname: scope-guard\ndescription: x\n---\nbody"
        )
        # Modular sibling with Skill() refs: must NOT become a node.
        (skill_dir / "modules").mkdir()
        (skill_dir / "modules" / "extra.md").write_text(
            "---\nname: extra\ndescription: shared module\n---\n"
            "Mentions `Skill(scribe:slop-detector)` but is not itself a skill."
        )
        # Stray SKILL.md inside docs/: wrong depth, must NOT become a node.
        docs_skill = tmp_path / "plugins" / "abstract" / "docs" / "examples" / "ignored"
        docs_skill.mkdir(parents=True)
        (docs_skill / "SKILL.md").write_text(
            "---\nname: ignored\ndescription: example only\n---\nbody"
        )
        # SKILL.md under plugins/<plugin>/scripts/: wrong second segment.
        scripts_dir = tmp_path / "plugins" / "abstract" / "scripts" / "leak"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "SKILL.md").write_text(
            "---\nname: leak\ndescription: x\n---\nbody"
        )

        graph = build_graph(tmp_path / "plugins")

        assert "imbue:scope-guard" in graph.nodes
        assert "abstract:ignored" not in graph.nodes
        assert "abstract:leak" not in graph.nodes
        assert "imbue:extra" not in graph.nodes
        # Modular .md must not contribute edges either: extra.md mentions
        # scribe:slop-detector but slop-detector isn't even a defined node
        # here, and the edge must not exist regardless.
        assert ("imbue:extra", "scribe:slop-detector") not in graph.edges
        assert ("imbue:scope-guard", "scribe:slop-detector") not in graph.edges

    @pytest.mark.unit
    def test_builds_edges_from_skill_references(self, tmp_path: Path) -> None:
        """Scenario: Skill() references become directed edges."""
        (tmp_path / "plugins" / "imbue" / "skills" / "scope-guard").mkdir(parents=True)
        (tmp_path / "plugins" / "scribe" / "skills" / "slop-detector").mkdir(
            parents=True
        )
        (
            tmp_path / "plugins" / "imbue" / "skills" / "scope-guard" / "SKILL.md"
        ).write_text(
            "---\nname: scope-guard\ndescription: x\n---\nUse `Skill(scribe:slop-detector)`."
        )
        (
            tmp_path / "plugins" / "scribe" / "skills" / "slop-detector" / "SKILL.md"
        ).write_text("---\nname: slop-detector\ndescription: x\n---\nbody")

        graph = build_graph(tmp_path / "plugins")
        assert ("imbue:scope-guard", "scribe:slop-detector") in graph.edges


class TestRankings:
    """Feature: Surface hubs (high inbound) and orchestrators (high outbound)."""

    @pytest.mark.unit
    def test_rank_hubs_returns_inbound_descending(self, tmp_path: Path) -> None:
        """Scenario: Most-referenced skills appear first."""
        # Create one target referenced by 3 sources
        for plugin in ["a", "b", "c"]:
            (tmp_path / "plugins" / plugin / "skills" / "src").mkdir(parents=True)
            (tmp_path / "plugins" / plugin / "skills" / "src" / "SKILL.md").write_text(
                "---\nname: src\ndescription: x\n---\nUse `Skill(target:popular)`."
            )
        (tmp_path / "plugins" / "target" / "skills" / "popular").mkdir(parents=True)
        (
            tmp_path / "plugins" / "target" / "skills" / "popular" / "SKILL.md"
        ).write_text("---\nname: popular\ndescription: x\n---\nbody")

        graph = build_graph(tmp_path / "plugins")
        hubs = rank_hubs(graph, top_n=5)
        assert hubs[0][0] == "target:popular"
        assert hubs[0][1] == 3

    @pytest.mark.unit
    def test_rank_orchestrators_returns_outbound_descending(
        self, tmp_path: Path
    ) -> None:
        """Scenario: Skills with many outbound references appear first."""
        (tmp_path / "plugins" / "orch" / "skills" / "main").mkdir(parents=True)
        (tmp_path / "plugins" / "orch" / "skills" / "main" / "SKILL.md").write_text(
            "---\nname: main\ndescription: x\n---\n"
            "Run `Skill(a:one)`, `Skill(b:two)`, `Skill(c:three)`."
        )
        for plugin, name in [("a", "one"), ("b", "two"), ("c", "three")]:
            (tmp_path / "plugins" / plugin / "skills" / name).mkdir(parents=True)
            (tmp_path / "plugins" / plugin / "skills" / name / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: x\n---\nbody"
            )

        graph = build_graph(tmp_path / "plugins")
        orchs = rank_orchestrators(graph, top_n=5)
        assert orchs[0][0] == "orch:main"
        assert orchs[0][1] == 3


class TestDetectIsolates:
    """Feature: Detect skills with zero inbound and zero outbound references."""

    @pytest.mark.unit
    def test_detects_zero_degree_skill(self, tmp_path: Path) -> None:
        """Scenario: A skill with no references is reported as isolate."""
        (tmp_path / "plugins" / "lonely" / "skills" / "isolated").mkdir(parents=True)
        (
            tmp_path / "plugins" / "lonely" / "skills" / "isolated" / "SKILL.md"
        ).write_text(
            "---\nname: isolated\ndescription: x\n---\nbody with no Skill() refs"
        )
        (tmp_path / "plugins" / "connected" / "skills" / "src").mkdir(parents=True)
        (tmp_path / "plugins" / "connected" / "skills" / "src" / "SKILL.md").write_text(
            "---\nname: src\ndescription: x\n---\nUse `Skill(other:dst)`."
        )
        (tmp_path / "plugins" / "other" / "skills" / "dst").mkdir(parents=True)
        (tmp_path / "plugins" / "other" / "skills" / "dst" / "SKILL.md").write_text(
            "---\nname: dst\ndescription: x\n---\nbody"
        )

        graph = build_graph(tmp_path / "plugins")
        isolates = detect_isolates(graph)
        assert "lonely:isolated" in isolates
        assert "connected:src" not in isolates
        assert "other:dst" not in isolates

    @pytest.mark.unit
    def test_isolates_excludes_skills_with_only_outbound(self, tmp_path: Path) -> None:
        """Scenario: Pure orchestrator (only outbound) is not an isolate."""
        (tmp_path / "plugins" / "src" / "skills" / "orch").mkdir(parents=True)
        (tmp_path / "plugins" / "src" / "skills" / "orch" / "SKILL.md").write_text(
            "---\nname: orch\ndescription: x\n---\nUse `Skill(other:dst)`."
        )
        (tmp_path / "plugins" / "other" / "skills" / "dst").mkdir(parents=True)
        (tmp_path / "plugins" / "other" / "skills" / "dst" / "SKILL.md").write_text(
            "---\nname: dst\ndescription: x\n---\nbody"
        )

        graph = build_graph(tmp_path / "plugins")
        isolates = detect_isolates(graph)
        assert "src:orch" not in isolates


class TestClassifyDanglingRefs:
    """Feature: Classify dangling references into bug / external / placeholder."""

    def _make_graph_with_refs(self, tmp_path: Path, src_body: str) -> SkillGraph:
        (tmp_path / "plugins" / "src" / "skills" / "main").mkdir(parents=True)
        (tmp_path / "plugins" / "src" / "skills" / "main" / "SKILL.md").write_text(
            f"---\nname: main\ndescription: x\n---\n{src_body}"
        )
        return build_graph(tmp_path / "plugins")

    @pytest.mark.unit
    def test_external_plugin_ref_classified_as_external(self, tmp_path: Path) -> None:
        """Scenario: A reference to a known external plugin is not a bug."""
        graph = self._make_graph_with_refs(
            tmp_path, "Use `Skill(superpowers:brainstorming)`."
        )
        result = classify_dangling_refs(graph)
        assert ("src:main", "superpowers:brainstorming") in result["external"]
        assert result["bugs"] == []

    @pytest.mark.unit
    def test_placeholder_ref_classified_as_placeholder(self, tmp_path: Path) -> None:
        """Scenario: A NAME-suffixed reference is template documentation."""
        graph = self._make_graph_with_refs(
            tmp_path, "Use `Skill(archetypes:architecture-paradigm-NAME)`."
        )
        result = classify_dangling_refs(graph)
        assert (
            "src:main",
            "archetypes:architecture-paradigm-NAME",
        ) in result["placeholders"]
        assert result["bugs"] == []

    @pytest.mark.unit
    def test_unknown_internal_ref_classified_as_bug(self, tmp_path: Path) -> None:
        """Scenario: An internal-looking ref to a missing skill is a bug."""
        graph = self._make_graph_with_refs(
            tmp_path, "Use `Skill(imbue:nonexistent-skill)`."
        )
        result = classify_dangling_refs(graph)
        assert ("src:main", "imbue:nonexistent-skill") in result["bugs"]
        assert result["external"] == []

    @pytest.mark.unit
    def test_bug_class_excludes_external_and_placeholder_refs(
        self, tmp_path: Path
    ) -> None:
        """Scenario: Only typos and retired skills count as bugs."""
        body = (
            "Use `Skill(superpowers:brainstorming)` and "
            "`Skill(archetypes:architecture-paradigm-NAME)` and "
            "`Skill(imbue:typo-skill)`."
        )
        graph = self._make_graph_with_refs(tmp_path, body)
        bugs = classify_dangling_refs(graph)["bugs"]
        assert bugs == [("src:main", "imbue:typo-skill")]

    @pytest.mark.unit
    def test_round_trip_fix_decrements_bug_count(self, tmp_path: Path) -> None:
        """Scenario: Removing one bug ref from source drops the count by 1.

        Encodes the audit's central round-trip claim documented in
        SKILL.md Verification: fixing a flagged ref must reduce the
        dangling-bug count. If a regex regression, stale-cache bug, or
        classification drift breaks the source-to-report round trip,
        this test fails before users act on a misleading report.
        """
        src_skill = tmp_path / "plugins" / "src" / "skills" / "main" / "SKILL.md"
        src_skill.parent.mkdir(parents=True)

        # GIVEN: source references two missing internal skills (both bugs)
        src_skill.write_text(
            "---\nname: main\ndescription: x\n---\n"
            "Use `Skill(imbue:typo-one)` and `Skill(imbue:typo-two)`."
        )
        initial_bugs = classify_dangling_refs(build_graph(tmp_path / "plugins"))["bugs"]
        assert len(initial_bugs) == 2

        # WHEN: one bug ref is removed from source and the graph is rebuilt
        src_skill.write_text(
            "---\nname: main\ndescription: x\n---\nUse `Skill(imbue:typo-two)`."
        )
        after_fix_bugs = classify_dangling_refs(build_graph(tmp_path / "plugins"))[
            "bugs"
        ]

        # THEN: the count drops by exactly 1 and the surviving ref is preserved
        assert len(after_fix_bugs) == len(initial_bugs) - 1
        assert after_fix_bugs == [("src:main", "imbue:typo-two")]

    @pytest.mark.unit
    def test_known_external_plugins_includes_superpowers(self) -> None:
        """Scenario: superpowers is recognised as an external ecosystem plugin."""
        assert "superpowers" in KNOWN_EXTERNAL_PLUGINS
        assert "elements-of-style" in KNOWN_EXTERNAL_PLUGINS

    @pytest.mark.unit
    def test_known_external_plugins_covers_every_referenced_absent_plugin(
        self,
    ) -> None:
        """Scenario: Every plugin referenced by repo skills but absent from
        plugins/ is on the allowlist, so a valid cross-marketplace ref is
        never counted as a dangling bug.
        """
        repo_root = Path(__file__).resolve().parents[4]
        plugins_root = repo_root / "plugins"
        on_disk = {d.name for d in plugins_root.iterdir() if d.is_dir()}

        referenced: set[str] = set()
        for skill_md in plugins_root.glob("*/skills/*/SKILL.md"):
            for plugin, _name in re.findall(
                r"Skill\(([a-z][a-z0-9-]*):([a-z][a-z0-9-]*)\)",
                skill_md.read_text(encoding="utf-8"),
            ):
                referenced.add(plugin)

        unresolved = {
            p
            for p in referenced
            if p not in on_disk
            and p not in KNOWN_EXTERNAL_PLUGINS
            and not _is_placeholder(p, "real-name")
        }
        assert unresolved == set(), (
            f"referenced plugins neither on disk nor allowlisted: {sorted(unresolved)}"
        )


class TestSkillNode:
    """Feature: SkillNode dataclass holds metadata for graph reporting."""

    @pytest.mark.unit
    def test_node_has_plugin_and_name(self) -> None:
        """Scenario: Node carries identity components for reporting."""
        node = SkillNode(
            plugin="imbue",
            name="scope-guard",
            path=Path("plugins/imbue/skills/scope-guard/SKILL.md"),
            description="Pre-implementation scope control.",
        )
        assert node.plugin == "imbue"
        assert node.name == "scope-guard"
        assert str(node) == "imbue:scope-guard"

    @pytest.mark.unit
    def test_node_role_defaults_to_empty(self) -> None:
        """Scenario: Legacy nodes without role: have empty role, not None."""
        node = SkillNode(
            plugin="imbue",
            name="scope-guard",
            path=Path("/tmp/SKILL.md"),
        )
        assert node.role == ""

    @pytest.mark.unit
    def test_node_carries_role_when_set(self) -> None:
        """Scenario: role= constructor argument is preserved."""
        node = SkillNode(
            plugin="scribe",
            name="slop-detector",
            path=Path("/tmp/SKILL.md"),
            role="library",
        )
        assert node.role == "library"


class TestRoleAwareClassification:
    """Feature: Role-aware audit classification per the taxonomy in
    docs/skill-integration-guide.md#skill-role-taxonomy.

    Each role has different expectations:
    - `entrypoint` skills are user-invoked. Zero inbound is normal.
    - `library` skills exist to be loaded. Zero inbound is a smell
      (genuinely uncalled).
    - `hook-target` skills are invoked by hooks. The audit cannot see
      that path, so zero inbound is normal.
    - Unset roles fall back to legacy isolate detection.
    """

    @pytest.mark.unit
    def test_valid_roles_constant(self) -> None:
        """Scenario: The taxonomy's three roles are exposed as a constant."""
        assert VALID_ROLES == {"entrypoint", "library", "hook-target"}

    @pytest.mark.unit
    def test_role_parsed_from_frontmatter(self, tmp_path: Path) -> None:
        """Scenario: A skill declaring role: library has node.role set."""
        (tmp_path / "plugins" / "scribe" / "skills" / "slop-detector").mkdir(
            parents=True
        )
        (
            tmp_path / "plugins" / "scribe" / "skills" / "slop-detector" / "SKILL.md"
        ).write_text(
            textwrap.dedent("""\
                ---
                name: slop-detector
                description: Detect AI slop.
                role: library
                ---
                Body.
                """)
        )

        graph = build_graph(tmp_path / "plugins")
        assert graph.nodes["scribe:slop-detector"].role == "library"

    @pytest.mark.unit
    def test_invalid_role_value_silently_dropped(self, tmp_path: Path) -> None:
        """Scenario: An unknown role: value is treated as unset rather than error.

        The audit must tolerate typos and future role additions
        that haven't reached the validator yet.
        """
        (tmp_path / "plugins" / "x" / "skills" / "y").mkdir(parents=True)
        (tmp_path / "plugins" / "x" / "skills" / "y" / "SKILL.md").write_text(
            textwrap.dedent("""\
                ---
                name: y
                description: x
                role: not-a-real-role
                ---
                Body.
                """)
        )
        graph = build_graph(tmp_path / "plugins")
        assert graph.nodes["x:y"].role == ""

    @pytest.mark.unit
    def test_library_with_zero_inbound_is_uncalled_not_isolate(
        self, tmp_path: Path
    ) -> None:
        """Scenario: role: library with zero inbound goes into
        uncalled_libraries, NOT isolates.

        The original audit's measurement bug flagged genuine libraries as
        orphans. With role: declared, the audit can place them in a
        dedicated bin that flags a library as unused without
        conflating it with truly-dangling skills.
        """
        (tmp_path / "plugins" / "lib" / "skills" / "uncalled").mkdir(parents=True)
        (tmp_path / "plugins" / "lib" / "skills" / "uncalled" / "SKILL.md").write_text(
            textwrap.dedent("""\
                ---
                name: uncalled
                description: A library no one calls yet.
                role: library
                ---
                Body.
                """)
        )

        graph = build_graph(tmp_path / "plugins")
        isolates = detect_isolates(graph)
        uncalled = detect_uncalled_libraries(graph)

        assert "lib:uncalled" not in isolates
        assert "lib:uncalled" in uncalled

    @pytest.mark.unit
    def test_entrypoint_with_zero_inbound_is_neither_isolate_nor_uncalled(
        self, tmp_path: Path
    ) -> None:
        """Scenario: role: entrypoint skills are user-invoked. Zero inbound
        is the normal case, not a defect.
        """
        (tmp_path / "plugins" / "p" / "skills" / "user-facing").mkdir(parents=True)
        (tmp_path / "plugins" / "p" / "skills" / "user-facing" / "SKILL.md").write_text(
            textwrap.dedent("""\
                ---
                name: user-facing
                description: User invokes via slash command.
                role: entrypoint
                ---
                Body.
                """)
        )

        graph = build_graph(tmp_path / "plugins")
        assert "p:user-facing" not in detect_isolates(graph)
        assert "p:user-facing" not in detect_uncalled_libraries(graph)

    @pytest.mark.unit
    def test_hook_target_with_zero_inbound_is_neither(self, tmp_path: Path) -> None:
        """Scenario: role: hook-target skills are invoked by hooks. The
        audit cannot see that path, so zero inbound is normal.
        """
        (tmp_path / "plugins" / "p" / "skills" / "hookable").mkdir(parents=True)
        (tmp_path / "plugins" / "p" / "skills" / "hookable" / "SKILL.md").write_text(
            textwrap.dedent("""\
                ---
                name: hookable
                description: Read by a PreToolUse hook.
                role: hook-target
                ---
                Body.
                """)
        )

        graph = build_graph(tmp_path / "plugins")
        assert "p:hookable" not in detect_isolates(graph)
        assert "p:hookable" not in detect_uncalled_libraries(graph)

    @pytest.mark.unit
    def test_unset_role_falls_back_to_legacy_isolate_detection(
        self, tmp_path: Path
    ) -> None:
        """Scenario: Skills without role: keep the legacy zero-degree rule.

        Backward compatibility: existing skills predate the convention
        and must not be silently reclassified.
        """
        (tmp_path / "plugins" / "p" / "skills" / "legacy").mkdir(parents=True)
        (tmp_path / "plugins" / "p" / "skills" / "legacy" / "SKILL.md").write_text(
            "---\nname: legacy\ndescription: x\n---\nbody"
        )

        graph = build_graph(tmp_path / "plugins")
        assert "p:legacy" in detect_isolates(graph)

    @pytest.mark.unit
    def test_classify_by_role_bins_skills(self, tmp_path: Path) -> None:
        """Scenario: classify_by_role returns a dict keyed by role with
        skills in each bin, plus an `unset` bin for legacy skills.
        """
        for role_value, skill_name in [
            ("entrypoint", "ep"),
            ("library", "lib"),
            ("hook-target", "ht"),
            ("", "legacy"),
        ]:
            (tmp_path / "plugins" / "p" / "skills" / skill_name).mkdir(parents=True)
            fm_extra = f"role: {role_value}\n" if role_value else ""
            (
                tmp_path / "plugins" / "p" / "skills" / skill_name / "SKILL.md"
            ).write_text(
                f"---\nname: {skill_name}\ndescription: x\n{fm_extra}---\nbody"
            )

        graph = build_graph(tmp_path / "plugins")
        bins = classify_by_role(graph)

        assert bins["entrypoint"] == ["p:ep"]
        assert bins["library"] == ["p:lib"]
        assert bins["hook-target"] == ["p:ht"]
        assert bins["unset"] == ["p:legacy"]


class TestThePlantedFixtureIsStillDetected:
    """Feature: the audit proves it can see before its clean report counts.

    Edges come from a regex over ``Skill(plugin:name)`` and frontmatter.
    A regex that stops matching turns every skill into an isolate and
    empties the dangling list, which reads as "no broken references".
    The fixture tree has a known answer: one bug-class dangling ref, one
    isolate, two edges. ``skill-graph-audit`` runs this first.
    """

    _ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "skill_graph"

    def test_known_answer_holds(self) -> None:
        graph = build_graph(self._ROOT)
        assert set(graph.nodes) == {
            "fixtureplugin:alpha",
            "fixtureplugin:beta",
            "fixtureplugin:gamma",
        }
        assert len(graph.edges) == 2
        assert classify_dangling_refs(graph)["bugs"] == [
            ("fixtureplugin:alpha", "fixtureplugin:absent")
        ]
        assert "fixtureplugin:gamma" in detect_isolates(graph)
        assert "fixtureplugin:beta" not in detect_isolates(graph)


class TestUntrustedFrontmatter:
    """SKILL.md frontmatter is file input: bad shapes are skipped, not fatal."""

    @pytest.mark.unit
    def test_malformed_yaml_frontmatter_is_reported_and_ignored(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Unparseable YAML adds no edges and names the failure on stderr."""
        skill = tmp_path / "plugins" / "src" / "skills" / "main"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: main\ndependencies: [unclosed\n---\nBody.\n"
        )
        graph = build_graph(tmp_path / "plugins")
        assert "src:main" in graph.nodes
        assert graph.edges == set()
        assert "malformed YAML frontmatter" in capsys.readouterr().err

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "deps_line",
        ["dependencies: other:helper", "dependencies: [3, '  ', ./local.md]"],
        ids=["scalar-not-list", "non-string-blank-and-path-entries"],
    )
    def test_unusable_dependency_entries_add_no_edges(
        self, tmp_path: Path, deps_line: str
    ) -> None:
        skill = tmp_path / "plugins" / "src" / "skills" / "main"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(f"---\nname: main\n{deps_line}\n---\nBody.\n")
        assert build_graph(tmp_path / "plugins").edges == set()


class TestCli:
    """main renders the report for a plugins tree as text or JSON."""

    _FIXTURE_ROOT = Path(__file__).parent.parent / "fixtures" / "skill_graph"

    @pytest.mark.unit
    def test_text_report_lists_totals_bugs_and_isolates(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(
            sys, "argv", ["skill_graph", "--plugins-root", str(self._FIXTURE_ROOT)]
        )
        assert main() == 0
        out = capsys.readouterr().out
        assert "Skills: 3" in out
        assert "Dangling references -- BUGS (1):" in out
        assert "fixtureplugin:alpha -> fixtureplugin:absent" in out
        assert "fixtureplugin:gamma" in out.split("Isolates", 1)[1]

    @pytest.mark.unit
    def test_json_report_written_to_output_file(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        out_file = tmp_path / "graph.json"
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "skill_graph",
                "--plugins-root",
                str(self._FIXTURE_ROOT),
                "--format",
                "json",
                "--output",
                str(out_file),
            ],
        )
        assert main() == 0
        report = json.loads(out_file.read_text())
        assert report["totals"]["skills"] == 3
        assert report["dangling_refs"]["bugs"] == [
            {"source": "fixtureplugin:alpha", "target": "fixtureplugin:absent"}
        ]
        assert capsys.readouterr().out == ""


class TestUnearnedUtilities:
    """shared-utility-consumer-rule.md: a utility skill earns two consumers.

    Utility-named (``*-core``, ``*-shared``, ``shared-*``, ``*-patterns``)
    skills older than 30 days with fewer than two inbound references are
    flagged, unless their frontmatter carries ``fold_back_exception``.
    """

    NOW = datetime(2026, 10, 28, tzinfo=timezone.utc)

    @staticmethod
    def _skill(root: Path, name: str, body: str = "", front: str = "") -> Path:
        path = root / "p" / "skills" / name / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text(f"---\nname: {name}\n{front}---\n{body}\n")
        return path

    def _flagged(self, root: Path, ages: dict[str, int]) -> list[str]:
        def added_at(skill_md: Path):
            return self.NOW - timedelta(days=ages[skill_md.parent.name])

        return detect_unearned_utilities(
            build_graph(root), root, added_at=added_at, now=self.NOW
        )

    def test_an_old_utility_with_no_consumer_is_flagged(self, tmp_path: Path) -> None:
        self._skill(tmp_path, "foo-core")
        assert self._flagged(tmp_path, {"foo-core": 40}) == ["p:foo-core"]

    def test_a_young_utility_is_in_its_grace_period(self, tmp_path: Path) -> None:
        self._skill(tmp_path, "shared-bits")
        assert self._flagged(tmp_path, {"shared-bits": 10}) == []

    def test_a_documented_exception_is_not_flagged(self, tmp_path: Path) -> None:
        self._skill(tmp_path, "bar-patterns", front="fold_back_exception: '#1'\n")
        assert self._flagged(tmp_path, {"bar-patterns": 90}) == []

    def test_a_skill_and_a_command_are_two_consumers(self, tmp_path: Path) -> None:
        self._skill(tmp_path, "qux-shared")
        self._skill(tmp_path, "user", body="Skill(p:qux-shared)")
        command = tmp_path / "p" / "commands" / "go.md"
        command.parent.mkdir(parents=True)
        command.write_text("Load p:qux-shared first.\n")
        ages = {"qux-shared": 90, "user": 90}
        assert self._flagged(tmp_path, ages) == []

    def test_one_consumer_is_not_enough(self, tmp_path: Path) -> None:
        self._skill(tmp_path, "qux-shared")
        self._skill(tmp_path, "user", body="Skill(p:qux-shared)")
        ages = {"qux-shared": 90, "user": 90}
        assert self._flagged(tmp_path, ages) == ["p:qux-shared"]

    def test_undated_utilities_are_reported_not_silently_skipped(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._skill(tmp_path, "foo-core")
        self._skill(tmp_path, "plain")

        flagged = detect_unearned_utilities(
            build_graph(tmp_path), tmp_path, added_at=lambda _path: None, now=self.NOW
        )

        assert flagged == []
        assert "1 utility-named skill(s) not judged" in capsys.readouterr().err

    def test_git_failure_is_reported_on_stderr(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A directory git refuses must not read as an empty history."""
        skill_md = tmp_path / "SKILL.md"
        skill_md.write_text("x")
        refused = subprocess.CompletedProcess(
            [], 128, stdout="", stderr="fatal: detected dubious ownership\n"
        )
        monkeypatch.setattr(subprocess, "run", lambda *_a, **_k: refused)

        assert _git_added_at(skill_md) is None
        assert "git log failed" in capsys.readouterr().err

    def test_missing_git_binary_is_reported_not_raised(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        skill_md = tmp_path / "SKILL.md"
        skill_md.write_text("x")

        def no_git(*_args: object, **_kwargs: object) -> None:
            raise FileNotFoundError("git")

        monkeypatch.setattr(subprocess, "run", no_git)

        assert _git_added_at(skill_md) is None
        assert "git unavailable" in capsys.readouterr().err

    def test_a_non_utility_name_is_never_flagged(self, tmp_path: Path) -> None:
        self._skill(tmp_path, "plain")
        assert self._flagged(tmp_path, {"plain": 400}) == []

    def test_the_report_carries_the_unearned_list(self, tmp_path: Path) -> None:
        self._skill(tmp_path, "foo-core")
        assert generate_report(tmp_path)["unearned_utilities"] == []

    def test_a_paradigm_named_core_is_not_a_utility(self, tmp_path: Path) -> None:
        """Functional Core is a paradigm's name, not a utility role."""
        self._skill(tmp_path, "architecture-paradigm-functional-core")
        ages = {"architecture-paradigm-functional-core": 400}
        assert self._flagged(tmp_path, ages) == []

    def test_without_yaml_the_check_reports_nothing_rather_than_guessing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without PyYAML every utility would look unconsumed."""
        monkeypatch.setattr(sys.modules["skill_graph"], "_yaml", None)
        self._skill(tmp_path, "foo-core")
        assert self._flagged(tmp_path, {"foo-core": 400}) == []


class TestAuditCost:
    """The audit reads each skill's frontmatter once and asks git only when needed."""

    NOW = datetime(2026, 10, 28, tzinfo=timezone.utc)

    def test_a_consumed_utility_is_never_dated(self, tmp_path: Path) -> None:
        """GIVEN a utility with two consumers THEN git is never asked its age."""
        TestUnearnedUtilities._skill(tmp_path, "qux-shared")
        TestUnearnedUtilities._skill(tmp_path, "user", body="Skill(p:qux-shared)")
        command = tmp_path / "p" / "commands" / "go.md"
        command.parent.mkdir(parents=True)
        command.write_text("Load p:qux-shared first.\n")

        def refuse(skill_md: Path) -> datetime:
            raise AssertionError(f"dated {skill_md}")

        flagged = detect_unearned_utilities(
            build_graph(tmp_path), tmp_path, added_at=refuse, now=self.NOW
        )
        assert flagged == []

    def test_a_hung_git_is_reported_not_waited_on(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        skill_md = tmp_path / "SKILL.md"
        skill_md.write_text("x")
        seen: dict[str, object] = {}

        def hang(*args: object, **kwargs: object) -> None:
            seen.update(kwargs)
            raise subprocess.TimeoutExpired("git", 1)

        monkeypatch.setattr(subprocess, "run", hang)

        assert _git_added_at(skill_md) is None
        assert seen.get("timeout")
        assert "git log timed out" in capsys.readouterr().err

    def test_frontmatter_is_parsed_once_per_skill(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The module the names above were imported from, without a second import.
        skill_graph = sys.modules["skill_graph"]
        calls: list[int] = []
        real = skill_graph._parse_frontmatter

        def counting(text: str) -> dict:
            calls.append(1)
            return real(text)

        monkeypatch.setattr(skill_graph, "_parse_frontmatter", counting)
        report = skill_graph.generate_report(
            Path(__file__).parent.parent / "fixtures" / "skill_graph"
        )
        assert len(calls) == report["totals"]["skills"]
