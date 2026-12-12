"""Structure and content tests for the code-refinement skill.

Validates that all skill artifacts exist with proper frontmatter,
cross-references are consistent, and fallback patterns are present.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

PLUGIN_ROOT = Path(__file__).parent.parent
SKILL_DIR = PLUGIN_ROOT / "skills" / "code-refinement"
MODULES_DIR = SKILL_DIR / "modules"
COMMANDS_DIR = PLUGIN_ROOT / "commands"
AGENTS_DIR = PLUGIN_ROOT / "agents"

EXPECTED_MODULES = [
    "duplication-analysis.md",
    "algorithm-efficiency.md",
    "clean-code-checks.md",
    "architectural-fit.md",
    "domain-terminology.md",
]


def _parse_frontmatter(path: Path) -> dict:
    """Extract YAML frontmatter from a markdown file."""
    text = path.read_text()
    if not text.startswith("---"):
        return {}
    end = text.index("---", 3)
    return yaml.safe_load(text[3:end]) or {}


class TestCodeRefinementSkillStructure:
    """
    Feature: Code refinement skill has valid structure

    As a plugin developer
    I want all skill artifacts to exist with proper metadata
    So that the skill loads correctly in Claude Code
    """

    @pytest.mark.unit
    def test_skill_file_exists(self):
        """Given the code-refinement skill, SKILL.md must exist."""
        assert (SKILL_DIR / "SKILL.md").exists()

    @pytest.mark.unit
    def test_skill_has_valid_frontmatter(self):
        """Given SKILL.md, it must have required frontmatter fields."""
        fm = _parse_frontmatter(SKILL_DIR / "SKILL.md")
        assert fm.get("name") == "code-refinement"
        assert "description" in fm
        assert fm.get("category") == "code-quality"
        assert "modules" in fm
        assert "dependencies" in fm

    @pytest.mark.unit
    @pytest.mark.parametrize("module_file", EXPECTED_MODULES)
    def test_module_exists(self, module_file):
        """Given expected modules, each file must exist."""
        assert (MODULES_DIR / module_file).exists(), f"Missing module: {module_file}"

    @pytest.mark.unit
    @pytest.mark.parametrize("module_file", EXPECTED_MODULES)
    def test_module_has_frontmatter(self, module_file):
        """Given a module file, it must have parent_skill reference."""
        fm = _parse_frontmatter(MODULES_DIR / module_file)
        assert fm.get("parent_skill") == "pensive:code-refinement"
        assert "estimated_tokens" in fm

    @pytest.mark.unit
    def test_skill_modules_list_matches_files(self):
        """Given SKILL.md modules list, all referenced files must exist."""
        fm = _parse_frontmatter(SKILL_DIR / "SKILL.md")
        for module_ref in fm.get("modules", []):
            path = SKILL_DIR / module_ref
            assert path.exists(), f"SKILL.md references missing module: {module_ref}"


class TestCodeRefinerAgent:
    """
    Feature: Code refiner agent has valid structure

    As a plugin developer
    I want the agent to have proper metadata and escalation config
    So that it orchestrates refinement correctly
    """

    @pytest.mark.unit
    def test_agent_exists(self):
        """Given the code-refiner agent, the file must exist."""
        assert (AGENTS_DIR / "code-refiner.md").exists()

    @pytest.mark.unit
    def test_agent_has_valid_frontmatter(self):
        """Given code-refiner.md, it must have model and escalation."""
        fm = _parse_frontmatter(AGENTS_DIR / "code-refiner.md")
        assert fm.get("name") == "code-refiner"
        assert fm.get("model") == "sonnet"
        assert "escalation" in fm
        assert fm["escalation"].get("to") == "opus"

    @pytest.mark.unit
    def test_agent_references_skill(self):
        """Given code-refiner agent, it must reference the skill."""
        text = (AGENTS_DIR / "code-refiner.md").read_text()
        assert "pensive:code-refinement" in text


class TestRefineCodeCommand:
    """
    Feature: Refine-code command has valid structure

    As a user
    I want /refine-code to have proper options and documentation
    So that I can use it effectively
    """

    @pytest.mark.unit
    def test_command_exists(self):
        """Given the refine-code command, the file must exist."""
        assert (COMMANDS_DIR / "refine-code.md").exists()

    @pytest.mark.unit
    def test_command_has_valid_frontmatter(self):
        """Given refine-code.md, it must have name and usage."""
        fm = _parse_frontmatter(COMMANDS_DIR / "refine-code.md")
        assert fm.get("name") == "refine-code"
        assert "usage" in fm

    @pytest.mark.unit
    def test_command_documents_fallbacks(self):
        """Given refine-code.md, it must document plugin fallbacks."""
        text = (COMMANDS_DIR / "refine-code.md").read_text()
        assert "Optional" in text or "optional" in text
        assert "Fallback" in text or "fallback" in text


class TestCleanupCommand:
    """
    Feature: Cleanup mode is available in unbloat command (conserve plugin)

    As a user
    I want /unbloat --cleanup to orchestrate multiple cleanup commands
    So that I get thorough codebase maintenance

    Note: The standalone /cleanup command was merged into /unbloat --cleanup.
    """

    CONSERVE_ROOT = PLUGIN_ROOT.parent / "conserve"

    @pytest.mark.unit
    def test_command_exists(self):
        """Given the unbloat command, the file must exist."""
        assert (self.CONSERVE_ROOT / "commands" / "unbloat.md").exists()

    @pytest.mark.unit
    def test_command_has_valid_frontmatter(self):
        """Given unbloat.md, it must have name and usage."""
        fm = _parse_frontmatter(self.CONSERVE_ROOT / "commands" / "unbloat.md")
        assert fm.get("name") == "unbloat"
        assert "usage" in fm

    @pytest.mark.unit
    def test_command_documents_graceful_degradation(self):
        """Given unbloat.md, document behavior when plugins missing."""
        text = (self.CONSERVE_ROOT / "commands" / "unbloat.md").read_text()
        assert "pensive" in text.lower()
        assert "Optional" in text or "optional" in text or "fallback" in text.lower()

    @pytest.mark.unit
    def test_command_references_sub_commands(self):
        """Given unbloat.md, it must reference bloat-scan and refine-code."""
        text = (self.CONSERVE_ROOT / "commands" / "unbloat.md").read_text()
        assert "/bloat-scan" in text
        assert "/refine-code" in text
        assert "/ai-hygiene-audit" in text


class TestCrossPluginFallbacks:
    """
    Feature: Cross-plugin references have proper fallbacks

    As a user with partial plugin installation
    I want skills to degrade gracefully
    So that I can use what's available without errors
    """

    @pytest.mark.unit
    def test_skill_documents_optional_dependencies(self):
        """Given SKILL.md, optional deps must have documented fallbacks."""
        text = (SKILL_DIR / "SKILL.md").read_text()
        # Must mention each optional plugin with fallback behavior
        assert "imbue" in text
        assert "conserve" in text
        assert "archetypes" in text
        # Must have fallback table or section
        assert "Fallback" in text or "fallback" in text

    @pytest.mark.unit
    def test_architectural_fit_has_two_modes(self):
        """Given architectural-fit module, support paradigm and principle modes."""
        text = (MODULES_DIR / "architectural-fit.md").read_text()
        assert "Mode 1" in text or "Paradigm-Aware" in text
        assert "Mode 2" in text or "Principle-Based" in text
        assert "fallback" in text.lower()

    @pytest.mark.unit
    def test_clean_code_checks_has_conserve_fallback(self):
        """Given clean-code-checks module, it must work without conserve plugin."""
        text = (MODULES_DIR / "clean-code-checks.md").read_text()
        assert "conserve" in text.lower()
        assert "Fallback" in text or "fallback" in text


class TestDomainTerminologyRenamesAreSafe:
    """A terminology pass must not trade one invented word for another, and
    must not break readers of renamed external names.

    Learned on a libp2p mesh codebase: "named peer" hid "bootstrap peer", a
    first grep pass missed verb and variable forms, and draft renames
    ("connected" for a direct-only set, "cadence" for "pacing") were wrong or
    home-grown until checked against the code.
    """

    _MODULE = MODULES_DIR / "domain-terminology.md"

    @pytest.mark.unit
    def test_skill_lists_the_terminology_module(self):
        """Given SKILL.md, the terminology module is loadable."""
        fm = _parse_frontmatter(SKILL_DIR / "SKILL.md")
        assert "modules/domain-terminology.md" in fm.get("modules", [])

    @pytest.mark.unit
    def test_module_requires_a_cited_source_for_each_replacement(self):
        """Given a proposed term, it must cite the field it comes from."""
        text = self._MODULE.read_text().lower()
        assert "source" in text
        assert "home-grown" in text

    @pytest.mark.unit
    def test_module_checks_overloads_and_synonyms(self):
        """Given a term, both one-word-two-meanings and two-words-one-meaning are checked."""
        text = self._MODULE.read_text().lower()
        assert "overload" in text
        assert "synonym" in text

    @pytest.mark.unit
    def test_module_says_an_empty_grep_proves_nothing(self):
        """Given a rename, every word-boundary hit is judged by meaning."""
        text = self._MODULE.read_text().lower()
        assert "empty grep" in text

    @pytest.mark.unit
    def test_module_gives_external_contracts_a_compatibility_path(self):
        """Given a renamed config key, env var, schema or wire name, old readers keep working."""
        text = self._MODULE.read_text().lower()
        assert "alias" in text
        assert "migration" in text
        assert "external contract" in text

    @pytest.mark.unit
    def test_module_commits_one_term_at_a_time_with_a_replayable_script(self):
        """Given several renames, each is its own reversible commit."""
        text = self._MODULE.read_text().lower()
        assert "one term per commit" in text
        assert "count assertion" in text


class TestTheRefinementLoopIsBoundedAndRecordBased:
    """The execution gate reads records and never overrides a harness stop.

    The skill once told the agent to "immediately resume with the next
    finding" when the harness fired a stop signal, which made the run the
    judge of its own completeness (ADR-0025).
    """

    _SKILL = (
        Path(__file__).resolve().parents[1] / "skills" / "code-refinement" / "SKILL.md"
    )

    def test_it_never_resumes_past_a_stop_signal(self) -> None:
        text = self._SKILL.read_text(encoding="utf-8")
        assert "immediately resume with the next finding" not in text
        assert "Do not resume past a stop signal" in text

    def test_it_names_a_wave_budget_and_the_record_it_reads(self) -> None:
        text = self._SKILL.read_text(encoding="utf-8")
        assert "max_waves" in text
        assert ".review/findings.json" in text


class TestPythonNameMatchesUseTheCensus:
    """Feature: one detector for one name defined in several places.

    conserve's competing-implementations census compares bodies, so a
    shared name is reported only when the bodies differ. The grep recipe
    these modules carried listed every repeated name, which on plugins/
    is mostly CLI scaffolding (docs/knowledge-corpus/decoherence.md).
    """

    @pytest.mark.parametrize(
        "module", ["duplication-analysis.md", "code-quality-analysis.md"]
    )
    def test_python_names_go_through_the_census(self, module: str) -> None:
        """The Python recipe is the census, not a name-only grep."""
        text = (MODULES_DIR / module).read_text()
        assert "competing_implementations" in text
        assert 'grep -rn "^def \\|^    def "' not in text
