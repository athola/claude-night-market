"""Tests for context-aware rule suggester."""

import json
import sys
import tempfile
from pathlib import Path

import pytest

from hookify.core.rule_engine import RuleEngine

try:
    from scripts.rule_suggester import (
        RULE_TEMPLATES,
        ProjectContext,
        RuleSuggestion,
        _format_rule_entry,
        detect_context,
        format_suggestions,
        suggest_rules,
    )
except ImportError:
    import sys

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from scripts.rule_suggester import (
        RULE_TEMPLATES,
        ProjectContext,
        RuleSuggestion,
        _format_rule_entry,
        detect_context,
        format_suggestions,
        suggest_rules,
    )


class TestDetectContext:
    """Test project context detection."""

    def test_detects_python_project(self):
        """Given pyproject.toml, detects Python language."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            (path / "pyproject.toml").touch()

            ctx = detect_context(path)

            assert "python" in ctx.languages

    def test_detects_git_repo(self):
        """Given .git directory, detects git."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            (path / ".git").mkdir()

            ctx = detect_context(path)

            assert ctx.has_git

    def test_detects_docker(self):
        """Given Dockerfile, detects docker."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            (path / "Dockerfile").touch()

            ctx = detect_context(path)

            assert ctx.has_docker

    def test_detects_javascript(self):
        """Given package.json, detects JavaScript."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            (path / "package.json").touch()

            ctx = detect_context(path)

            assert "javascript" in ctx.languages


class TestSuggestRules:
    """Test rule suggestion logic."""

    def test_suggests_git_rules_for_git_repo(self):
        """Given git context, suggests git-related rules."""
        ctx = ProjectContext(has_git=True)

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "block-force-push-main" in names

    def test_suggests_python_rules(self):
        """Given Python context, suggests Python rules."""
        ctx = ProjectContext(languages=["python"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert any("pip" in n for n in names)

    def test_sorts_by_relevance(self):
        """Suggestions are sorted by relevance descending."""
        ctx = ProjectContext(has_git=True, languages=["python"])

        suggestions = suggest_rules(ctx)

        relevances = [s.relevance for s in suggestions]
        assert relevances == sorted(relevances, reverse=True)

    def test_suggests_docker_rules(self):
        """Given Docker context, suggests Docker rules."""
        ctx = ProjectContext(has_docker=True)

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert any("docker" in n for n in names)

    def test_suggests_javascript_rules(self):
        """Given JavaScript context, suggests npm-related rules."""
        ctx = ProjectContext(languages=["javascript"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert any("npm" in n for n in names)


class TestDetectContextEdgeCases:
    """Test additional context detection scenarios."""

    def test_detects_rust_project(self):
        """Given Cargo.toml, detects Rust language."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            (path / "Cargo.toml").touch()

            ctx = detect_context(path)

            assert "rust" in ctx.languages

    def test_detects_go_project(self):
        """Given go.mod, detects Go language."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            (path / "go.mod").touch()

            ctx = detect_context(path)

            assert "go" in ctx.languages

    def test_detects_typescript(self):
        """Given package.json and tsconfig.json, detects TypeScript."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            (path / "package.json").touch()
            (path / "tsconfig.json").touch()

            ctx = detect_context(path)

            assert "javascript" in ctx.languages
            assert "typescript" in ctx.languages

    def test_detects_monorepo(self):
        """Given packages directory, detects monorepo type."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            (path / "packages").mkdir()

            ctx = detect_context(path)

            assert ctx.project_type == "monorepo"

    def test_detects_ci(self):
        """Given .github/workflows, detects CI."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            (path / ".github" / "workflows").mkdir(parents=True)

            ctx = detect_context(path)

            assert ctx.has_ci

    def test_detects_docker_compose(self):
        """Given docker-compose.yml, detects Docker."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            (path / "docker-compose.yml").touch()

            ctx = detect_context(path)

            assert ctx.has_docker


class TestNewLanguageTemplates:
    """Test TypeScript, Go, and Rust rule suggestions."""

    # TypeScript

    def test_suggests_typescript_rules_for_typescript_project(self):
        """Given TypeScript context, suggests TypeScript rules."""
        ctx = ProjectContext(languages=["typescript"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "block-npm-audit-bypass" in names

    def test_typescript_warn_no_lockfile(self):
        """Given TypeScript context, includes warn-no-lockfile rule."""
        ctx = ProjectContext(languages=["typescript"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "warn-no-lockfile" in names

    def test_typescript_block_any_type(self):
        """Given TypeScript context, includes block-any-type rule."""
        ctx = ProjectContext(languages=["typescript"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "block-any-type" in names

    def test_typescript_templates_have_required_fields(self):
        """All TypeScript templates have the required RuleSuggestion fields."""
        for template in RULE_TEMPLATES["typescript"]:
            assert template.name, "name must not be empty"
            assert template.description, "description must not be empty"
            assert 0.0 <= template.relevance <= 1.0, "relevance must be in [0, 1]"
            assert template.reason, "reason must not be empty"
            assert template.category in (
                "security",
                "quality",
                "workflow",
            ), f"unexpected category: {template.category}"
            assert template.rule_template, "rule_template must not be empty"

    # Go

    def test_suggests_go_rules_for_go_project(self):
        """Given Go context, suggests Go rules."""
        ctx = ProjectContext(languages=["go"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "block-go-vet-bypass" in names

    def test_go_warn_no_mod_tidy(self):
        """Given Go context, includes warn-no-mod-tidy rule."""
        ctx = ProjectContext(languages=["go"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "warn-no-mod-tidy" in names

    def test_go_block_unsafe_import(self):
        """Given Go context, includes block-unsafe-import rule."""
        ctx = ProjectContext(languages=["go"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "block-unsafe-import" in names

    def test_go_templates_have_required_fields(self):
        """All Go templates have the required RuleSuggestion fields."""
        for template in RULE_TEMPLATES["go"]:
            assert template.name, "name must not be empty"
            assert template.description, "description must not be empty"
            assert 0.0 <= template.relevance <= 1.0, "relevance must be in [0, 1]"
            assert template.reason, "reason must not be empty"
            assert template.category in (
                "security",
                "quality",
                "workflow",
            ), f"unexpected category: {template.category}"
            assert template.rule_template, "rule_template must not be empty"

    # Rust

    def test_suggests_rust_rules_for_rust_project(self):
        """Given Rust context, suggests Rust rules."""
        ctx = ProjectContext(languages=["rust"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "block-clippy-bypass" in names

    def test_rust_warn_no_audit(self):
        """Given Rust context, includes warn-no-audit rule."""
        ctx = ProjectContext(languages=["rust"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "warn-no-audit" in names

    def test_rust_block_unsafe_without_comment(self):
        """Given Rust context, includes block-unsafe-without-comment rule."""
        ctx = ProjectContext(languages=["rust"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "block-unsafe-without-comment" in names

    def test_rust_templates_have_required_fields(self):
        """All Rust templates have the required RuleSuggestion fields."""
        for template in RULE_TEMPLATES["rust"]:
            assert template.name, "name must not be empty"
            assert template.description, "description must not be empty"
            assert 0.0 <= template.relevance <= 1.0, "relevance must be in [0, 1]"
            assert template.reason, "reason must not be empty"
            assert template.category in (
                "security",
                "quality",
                "workflow",
            ), f"unexpected category: {template.category}"
            assert template.rule_template, "rule_template must not be empty"

    # Cross-language

    def test_no_cross_language_bleed(self):
        """Go rules are not returned for a Python-only project."""
        ctx = ProjectContext(languages=["python"])

        suggestions = suggest_rules(ctx)

        names = [s.name for s in suggestions]
        assert "block-go-vet-bypass" not in names
        assert "block-clippy-bypass" not in names
        assert "block-any-type" not in names


class TestFormatSuggestions:
    """Test suggestion formatting."""

    def test_formats_as_text(self):
        """Given text format, returns markdown output."""
        ctx = ProjectContext(has_git=True, languages=["python"])
        suggestions = [
            RuleSuggestion(
                name="test-rule",
                description="A test rule",
                relevance=0.9,
                reason="Testing",
                category="test",
                rule_template="---\nname: test\n---",
            )
        ]

        output = format_suggestions(suggestions, ctx, "text")

        assert "# Hookify Rule Suggestions" in output
        assert "test-rule" in output
        assert "90%" in output  # Relevance formatted as percentage

    def test_formats_as_json(self):
        """Given json format, returns valid JSON output."""
        ctx = ProjectContext(has_git=True, languages=["python"])
        suggestions = [
            RuleSuggestion(
                name="test-rule",
                description="A test rule",
                relevance=0.9,
                reason="Testing",
                category="test",
                rule_template="---\nname: test\n---",
            )
        ]

        output = format_suggestions(suggestions, ctx, "json")

        # Should be valid JSON
        parsed = json.loads(output)
        assert "context" in parsed
        assert "suggestions" in parsed
        assert parsed["context"]["has_git"] is True


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.config_loader import ConfigLoader  # noqa: E402 - path injected above


def _all_templates():
    """Every shipped template, flattened, with its language."""
    return [
        pytest.param(language, template, id=f"{language}-{template.name}")
        for language, templates in RULE_TEMPLATES.items()
        for template in templates
    ]


def test_template_discovery_is_not_empty():
    """An empty parametrize list would make the guard below vacuous."""
    assert len(_all_templates()) > 5


@pytest.mark.parametrize("language,template", _all_templates())
def test_every_shipped_template_actually_loads(language, template):
    """A template hookify cannot load must not ship as a suggestion.

    ``assert template.rule_template`` is string truthiness: it passes for
    any non-empty text. Measured against ConfigLoader, all 15 shipped
    templates failed to load. Fourteen omitted the required ``enabled``
    field, and warn-commit-no-message carried invalid YAML, because a
    single-quoted scalar escapes a quote by doubling it rather than with a
    backslash. Every one of them was offered to users as a ready rule.
    """
    frontmatter, _ = ConfigLoader()._parse_markdown(template.rule_template)
    assert frontmatter["name"] == template.name
    assert frontmatter["enabled"] is True
    assert frontmatter["event"]


@pytest.mark.parametrize("language,template", _all_templates())
def test_every_shipped_template_builds_a_rule(tmp_path: Path, language, template):
    """A suggested rule is one config_loader turns into a RuleConfig.

    Parsing the frontmatter is not enough: the Go, Rust and TypeScript
    file rules used event file_write, operator matches and field path,
    which RuleConfig and Condition reject or the rule engine never fills,
    so installing them yielded no rule.
    """
    rule_file = tmp_path / f"hookify.{template.name}.local.md"
    rule_file.write_text(template.rule_template)

    rule = ConfigLoader(user_rules_dir=tmp_path, include_bundled=False).load_rule(
        rule_file
    )
    assert rule.name == template.name


def test_suggested_typescript_any_rule_fires_on_a_ts_write(tmp_path: Path) -> None:
    """The installed block-any-type rule blocks writing `: any` to a .ts file."""
    template = next(
        t for t in RULE_TEMPLATES["typescript"] if t.name == "block-any-type"
    )
    rule_file = tmp_path / "hookify.block-any-type.local.md"
    rule_file.write_text(template.rule_template)
    rule = ConfigLoader(user_rules_dir=tmp_path, include_bundled=False).load_rule(
        rule_file
    )
    engine = RuleEngine([rule])
    text = "let x: any = 1"

    hits = engine.evaluate_event(
        "file", {"file_path": "src/app.ts", "new_text": text, "content": text}
    )
    misses = engine.evaluate_event(
        "file", {"file_path": "src/app.py", "new_text": text, "content": text}
    )

    assert [r.action for r in hits] == ["block"]
    assert misses == []


class TestFormatRuleEntry:
    """Tests for the _format_rule_entry helper."""

    def _make_suggestion(self) -> RuleSuggestion:
        return RuleSuggestion(
            name="test-rule",
            description="A test rule",
            relevance=0.75,
            reason="Test project detected",
            category="quality",
            rule_template="---\nname: test-rule\nevent: bash\n---",
        )

    def test_name_heading(self):
        lines = _format_rule_entry(self._make_suggestion())
        assert lines[0] == "### test-rule"

    def test_relevance_percentage(self):
        lines = _format_rule_entry(self._make_suggestion())
        assert "75%" in lines[1]

    def test_category(self):
        lines = _format_rule_entry(self._make_suggestion())
        assert "quality" in lines[1]

    def test_reason(self):
        lines = _format_rule_entry(self._make_suggestion())
        assert "Test project detected" in lines[2]

    def test_yaml_fence(self):
        lines = _format_rule_entry(self._make_suggestion())
        fence_start = lines.index("```yaml")
        fence_end = lines.index("```", fence_start + 1)
        template = "\n".join(lines[fence_start + 1 : fence_end])
        assert template == "---\nname: test-rule\nevent: bash\n---"
        assert lines[-1] == ""

    def test_format_uses_helper(self):
        """format_suggestions renders each entry exactly as the helper does."""
        s = self._make_suggestion()
        ctx = ProjectContext(languages=[], has_git=True, project_type="app")
        output = format_suggestions([s], ctx, "text")
        assert output.endswith("\n".join(_format_rule_entry(s)))
