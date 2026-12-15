"""Test suite for template_loader module.

Following BDD principles with Given/When/Then structure.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from template_loader import TemplateLoader, create_custom_template_dir


@pytest.mark.unit
class TestTemplateLoaderInitialization:
    """Test TemplateLoader initialization behavior."""

    def test_initialization_with_language(self):
        """Given a language, when initializing loader, then stores language."""
        # When
        loader = TemplateLoader("python")

        # Then
        assert loader.language == "python"

    def test_initialization_creates_search_paths(self):
        """Given a language, when initializing loader, then creates search paths."""
        # When
        loader = TemplateLoader("python")

        # Then
        assert isinstance(loader.search_paths, list)


@pytest.mark.unit
class TestSearchPathGeneration:
    """Test template search path generation behavior."""

    def test_search_paths_includes_default_plugin_templates(self):
        """Given any language, when getting search paths, then includes plugin templates."""
        # When
        loader = TemplateLoader("python")

        # Then
        # Default path should be last (lowest priority)
        assert any("templates" in str(path) for path in loader.search_paths)

    def test_search_paths_priority_order(self, tmp_path, monkeypatch):
        """Given multiple template locations, when getting search paths, then orders by priority."""
        # Given - create all possible template locations
        home_dir = tmp_path / "home"
        home_templates = home_dir / ".claude" / "attune" / "templates" / "python"
        home_templates.mkdir(parents=True)

        monkeypatch.setenv("HOME", str(home_dir))
        monkeypatch.chdir(tmp_path)

        # When
        loader = TemplateLoader("python")

        # Then
        # User templates should have higher priority than default
        path_strs = [str(p) for p in loader.search_paths]
        assert any(".claude" in p for p in path_strs)

    @patch.dict("os.environ", {"ATTUNE_TEMPLATES_PATH": "/custom/templates"})
    def test_search_paths_respects_environment_variable(self, tmp_path):
        """Given ATTUNE_TEMPLATES_PATH env var, when getting search paths, then includes custom path."""
        # Given
        custom_path = tmp_path / "custom" / "templates" / "python"
        custom_path.mkdir(parents=True)

        with patch.dict(
            "os.environ",
            {"ATTUNE_TEMPLATES_PATH": str(tmp_path / "custom" / "templates")},
        ):
            # When
            loader = TemplateLoader("python")

            # Then
            assert any("custom" in str(path) for path in loader.search_paths)
            assert loader.language == "python"

    def test_search_paths_excludes_nonexistent_paths(self, tmp_path, monkeypatch):
        """Given non-existent template directories, when getting search paths, then excludes them."""
        # Given - use a temp home directory with no templates
        home_dir = tmp_path / "empty_home"
        home_dir.mkdir()
        monkeypatch.setenv("HOME", str(home_dir))

        # When
        loader = TemplateLoader("python")

        # Then - non-existent user template path must not appear
        user_path = home_dir / ".claude" / "attune" / "templates" / "python"
        assert user_path not in loader.search_paths
        # All included paths must actually exist
        for p in loader.search_paths:
            assert p.exists(), f"Non-existent path included: {p}"


@pytest.mark.unit
class TestGetAllTemplates:
    """Test getting all templates behavior."""

    def test_get_all_templates_returns_list(self, tmp_path):
        """Given template directories, when getting all templates, then returns list."""
        # Given
        template_dir = tmp_path / "templates" / "python"
        template_dir.mkdir(parents=True)
        (template_dir / "test.template").write_text("content")

        loader = TemplateLoader("python")
        loader.search_paths = [template_dir]

        # When
        templates = loader.get_all_templates()

        # Then
        assert isinstance(templates, list)
        assert len(templates) > 0

    def test_get_all_templates_finds_nested_templates(self, tmp_path):
        """Given nested template directories, when getting all, then finds all templates."""
        # Given
        template_dir = tmp_path / "templates" / "python"
        template_dir.mkdir(parents=True)

        workflows_dir = template_dir / "workflows"
        workflows_dir.mkdir()

        (template_dir / "root.template").write_text("root")
        (workflows_dir / "nested.template").write_text("nested")

        loader = TemplateLoader("python")
        loader.search_paths = [template_dir]

        # When
        templates = loader.get_all_templates()

        # Then
        assert len(templates) == 2
        template_names = [t.name for t in templates]
        assert "root.template" in template_names
        assert "nested.template" in template_names

    def test_get_all_templates_deduplicates_by_priority(self, tmp_path):
        """Given duplicate templates in multiple paths, when getting all, then uses highest priority."""
        # Given
        high_priority = tmp_path / "high"
        high_priority.mkdir()
        (high_priority / "test.template").write_text("high")

        low_priority = tmp_path / "low"
        low_priority.mkdir()
        (low_priority / "test.template").write_text("low")

        loader = TemplateLoader("python")
        loader.search_paths = [high_priority, low_priority]

        # When
        templates = loader.get_all_templates()

        # Then
        assert len(templates) == 1
        assert templates[0].read_text() == "high"

    def test_get_all_templates_only_includes_template_files(self, tmp_path):
        """Given mixed file types, when getting all templates, then only includes .template files."""
        # Given
        template_dir = tmp_path / "templates" / "python"
        template_dir.mkdir(parents=True)

        (template_dir / "valid.template").write_text("template")
        (template_dir / "not_template.txt").write_text("text")
        (template_dir / "README.md").write_text("readme")

        loader = TemplateLoader("python")
        loader.search_paths = [template_dir]

        # When
        templates = loader.get_all_templates()

        # Then
        assert len(templates) == 1
        assert templates[0].name == "valid.template"


@pytest.mark.unit
class TestCreateCustomTemplateDir:
    """Test custom template directory creation behavior."""

    def test_create_custom_template_dir_user_location(self, tmp_path, monkeypatch):
        """Given 'user' location, when creating custom dir, then creates in home directory."""
        # Given
        home_dir = tmp_path / "home"
        home_dir.mkdir()
        monkeypatch.setenv("HOME", str(home_dir))

        # When
        result_path = create_custom_template_dir("python", "user")

        # Then
        assert result_path.exists()
        assert ".claude" in str(result_path)
        assert "attune" in str(result_path)
        assert "python" in str(result_path)

    def test_create_custom_template_dir_project_location(self, tmp_path, monkeypatch):
        """Given 'project' location, when creating custom dir, then creates in current directory."""
        # Given
        monkeypatch.chdir(tmp_path)

        # When
        result_path = create_custom_template_dir("python", "project")

        # Then
        assert result_path.exists()
        assert ".attune" in str(result_path)
        assert "python" in str(result_path)

    def test_create_custom_template_dir_creates_workflows_subdir(
        self, tmp_path, monkeypatch
    ):
        """Given any location, when creating custom dir, then creates workflows subdirectory."""
        # Given
        monkeypatch.chdir(tmp_path)

        # When
        result_path = create_custom_template_dir("python", "project")

        # Then
        workflows_dir = result_path / "workflows"
        assert workflows_dir.exists()
        assert workflows_dir.is_dir()

    def test_create_custom_template_dir_idempotent(self, tmp_path, monkeypatch):
        """Given existing custom dir, when creating again, then succeeds without error."""
        # Given
        monkeypatch.chdir(tmp_path)
        first_path = create_custom_template_dir("python", "project")

        # When
        second_path = create_custom_template_dir("python", "project")

        # Then
        assert first_path == second_path
        assert second_path.exists()

    def test_create_custom_template_dir_for_rust(self, tmp_path, monkeypatch):
        """Given rust language, when creating custom dir, then creates rust templates directory."""
        # Given
        monkeypatch.chdir(tmp_path)

        # When
        result_path = create_custom_template_dir("rust", "project")

        # Then
        assert "rust" in str(result_path)
        assert result_path.exists()

    def test_create_custom_template_dir_for_typescript(self, tmp_path, monkeypatch):
        """Given typescript language, when creating custom dir, then creates typescript templates directory."""
        # Given
        monkeypatch.chdir(tmp_path)

        # When
        result_path = create_custom_template_dir("typescript", "project")

        # Then
        assert "typescript" in str(result_path)
        assert result_path.exists()


@pytest.mark.bdd
class TestTemplateLoaderBehavior:
    """BDD-style tests for TemplateLoader workflows."""

    def test_scenario_collect_all_unique_templates(self, tmp_path):
        """Scenario: Collecting all unique templates from multiple sources.

        Given templates exist in multiple directories
        And some templates have the same name
        When I get all templates
        Then it should return each unique template once
        And use higher priority versions for duplicates
        """
        # Given
        high_priority = tmp_path / "high"
        high_priority.mkdir()
        (high_priority / "common.template").write_text("high priority common")
        (high_priority / "unique_high.template").write_text("unique high")

        low_priority = tmp_path / "low"
        low_priority.mkdir()
        (low_priority / "common.template").write_text("low priority common")
        (low_priority / "unique_low.template").write_text("unique low")

        # When
        loader = TemplateLoader("python")
        loader.search_paths = [high_priority, low_priority]
        templates = loader.get_all_templates()

        # Then
        assert len(templates) == 3  # common (from high), unique_high, unique_low
        template_contents = {t.name: t.read_text() for t in templates}
        assert template_contents["common.template"] == "high priority common"
        assert "unique_high.template" in template_contents
        assert "unique_low.template" in template_contents


@pytest.mark.unit
class TestShowTemplateSources:
    """Test show_template_sources prints search paths and resolution."""

    def test_show_template_sources_prints_paths(self, tmp_path, capsys):
        """Given search paths, when showing sources, then prints each path."""
        # Given
        path_a = tmp_path / "path_a"
        path_a.mkdir()
        (path_a / "file.template").write_text("content")

        loader = TemplateLoader("python")
        loader.search_paths = [path_a]

        # When
        loader.show_template_sources()

        # Then
        captured = capsys.readouterr().out
        assert "Template Search Paths:" in captured
        assert str(path_a) in captured
        assert "1 templates" in captured

    def test_show_template_sources_labels_custom_and_default(self, tmp_path, capsys):
        """Given custom and default paths, when showing sources, then labels them."""
        # Given
        custom_path = tmp_path / ".claude" / "attune" / "templates"
        custom_path.mkdir(parents=True)
        (custom_path / "a.template").write_text("custom")

        default_path = tmp_path / "defaults"
        default_path.mkdir()
        (default_path / "b.template").write_text("default")

        loader = TemplateLoader("python")
        loader.search_paths = [custom_path, default_path]

        # When
        loader.show_template_sources()

        # Then
        captured = capsys.readouterr().out
        assert "Template Resolution:" in captured
        assert "custom" in captured
        assert "default" in captured

    def test_show_template_sources_empty_paths(self, tmp_path, capsys):
        """Given no search paths, when showing sources, then prints header only."""
        # Given
        loader = TemplateLoader("python")
        loader.search_paths = []

        # When
        loader.show_template_sources()

        # Then
        captured = capsys.readouterr().out
        assert "Template Search Paths:" in captured
        assert "Template Resolution:" in captured


@pytest.mark.unit
class TestCreateCustomTemplateDirLanguages:
    """Parametrized tests for create_custom_template_dir across languages."""

    @pytest.mark.parametrize(
        "language",
        ["python", "rust", "typescript"],
        ids=["python", "rust", "typescript"],
    )
    def test_create_custom_template_dir_creates_for_language(
        self, tmp_path, monkeypatch, language
    ):
        """Given a language, when creating custom dir, then directory name matches."""
        # Given
        monkeypatch.chdir(tmp_path)

        # When
        result_path = create_custom_template_dir(language, "project")

        # Then
        assert language in str(result_path)
        assert result_path.exists()
        assert (result_path / "workflows").exists()
