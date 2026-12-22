"""Tests for the Makefile dogfooder script.

Tests the key functionality of the refactored module:
- YAML target catalog loading
- MakefileDogfooder initialization and configuration modes
- .PHONY block parsing and target extraction
- Plugin analysis, coverage scoring, and report generation
- Documentation command extraction
- Makefile synthesis and generation
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from dogfooder import (
    DocumentationCommandExtractor,
    MakefileDogfooder,
    MakefileTargetGenerator,
    load_target_catalog,
)


def _ship_commands(plugin_dir: Path, *names: str) -> None:
    """Create commands/<name>.md, so the plugin owns what its README names."""
    (plugin_dir / "commands").mkdir(parents=True, exist_ok=True)
    for name in names:
        (plugin_dir / "commands" / f"{name}.md").write_text(f"# {name}\n")


class TestTargetCatalogLoading:
    """Tests for YAML target catalog loading."""

    def test_load_target_catalog_returns_dict(self) -> None:
        """Test that load_target_catalog returns expected structure."""
        catalog = load_target_catalog()

        assert isinstance(catalog, dict)
        assert "essential_targets" in catalog
        assert "recommended_targets" in catalog
        assert "convenience_targets" in catalog
        assert "skip_dirs" in catalog

    def test_essential_targets_have_required_keys(self) -> None:
        """Test that essential targets have expected structure.

        Note: YAML catalog uses dict format {name: description}
        """
        catalog = load_target_catalog()
        essential = catalog["essential_targets"]

        assert isinstance(essential, dict)
        assert len(essential) > 0

        for name, description in essential.items():
            assert isinstance(name, str)
            assert isinstance(description, str)
            assert len(description) > 0

    def test_skip_dirs_is_list(self) -> None:
        """Test that skip_dirs is a list of strings."""
        catalog = load_target_catalog()
        skip_dirs = catalog["skip_dirs"]

        assert isinstance(skip_dirs, list)
        assert all(isinstance(d, str) for d in skip_dirs)


class TestMakefileDogfooderInit:
    """Tests for MakefileDogfooder initialization."""

    def test_init_loads_catalog(self) -> None:
        """Test that MakefileDogfooder loads target catalog on init."""
        dogfooder = MakefileDogfooder()

        assert hasattr(dogfooder, "essential_targets")
        assert hasattr(dogfooder, "recommended_targets")
        assert hasattr(dogfooder, "convenience_targets")
        assert hasattr(dogfooder, "skip_dirs")

    def test_init_with_custom_root_dir(self, tmp_path: Path) -> None:
        """Test initialization with custom root directory."""
        dogfooder = MakefileDogfooder(root_dir=tmp_path)

        assert dogfooder.root_dir == tmp_path

    def test_init_verbose_mode(self) -> None:
        """Test verbose mode flag."""
        dogfooder = MakefileDogfooder(verbose=True)

        assert dogfooder.verbose is True

    def test_init_explain_mode(self) -> None:
        """Test explain mode flag."""
        dogfooder = MakefileDogfooder(explain=True)

        assert dogfooder.explain is True


class TestIncludeParsing:
    """Tests for include directive handling in Makefile content."""

    def test_makefile_with_include_directive(self, tmp_path: Path) -> None:
        """Test that Makefiles with include directives are handled correctly."""
        plugin_dir = tmp_path / "plugins" / "testplugin"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text("Use `/my-cmd` here.\n")
        (plugin_dir / "Makefile").write_text(
            "include ../shared/Makefile.common\n\n.PHONY: help\nhelp:\n\t@echo help\n"
        )

        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("testplugin")

        # Should still analyze the plugin despite include directives
        assert finding["commands_documented"] == 1

    def test_makefile_without_includes(self, tmp_path: Path) -> None:
        """Test that Makefiles without include directives work normally."""
        plugin_dir = tmp_path / "plugins" / "testplugin"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text("Use `/my-cmd` here.\n")
        (plugin_dir / "Makefile").write_text(".PHONY: help\nhelp:\n\t@echo help\n")

        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("testplugin")

        assert finding["commands_documented"] == 1


class TestPhonyRecognition:
    """Tests for .PHONY target recognition via _find_phony_block."""

    def test_single_phony_declaration(self, tmp_path: Path) -> None:
        """Test parsing single .PHONY declaration."""
        dogfooder = MakefileDogfooder(root_dir=tmp_path)

        content = ".PHONY: help test build\n\nhelp:\n\t@echo help\n"
        phony_lines = dogfooder._find_phony_block(content)

        assert len(phony_lines) >= 1
        assert ".PHONY:" in phony_lines[0]
        targets = dogfooder._extract_phony_targets(phony_lines)
        assert "help" in targets
        assert "test" in targets
        assert "build" in targets

    def test_multiple_phony_declarations(self, tmp_path: Path) -> None:
        """Test parsing multi-line .PHONY declaration with continuations."""
        dogfooder = MakefileDogfooder(root_dir=tmp_path)

        content = (
            ".PHONY: help test \\\n"
            "\tbuild validate \\\n"
            "\tclean\n"
            "\n"
            "help:\n"
            "\t@echo help\n"
        )
        phony_lines = dogfooder._find_phony_block(content)

        assert len(phony_lines) == 3
        targets = dogfooder._extract_phony_targets(phony_lines)
        assert "help" in targets
        assert "test" in targets
        assert "build" in targets
        assert "validate" in targets
        assert "clean" in targets


class TestPluginTypeDetection:
    """Tests for plugin structure detection via analyze_plugin."""

    def test_leaf_plugin_type(self, tmp_path: Path) -> None:
        """Test analysis of a standard plugin with commands and Makefile."""
        plugin_dir = tmp_path / "plugins" / "leaf"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text("Use `/validate` to check.\n")
        (plugin_dir / "Makefile").write_text(
            ".PHONY: help demo-validate\n"
            "help:\n\t@echo help\n"
            "demo-validate:\n\t@echo demo\n"
        )

        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("leaf")

        assert finding["commands_documented"] == 1
        assert finding["coverage_percent"] > 0

    def test_aggregator_plugin_type(self, tmp_path: Path) -> None:
        """Test analysis of a plugin with delegation-style Makefile."""
        plugin_dir = tmp_path / "plugins" / "aggregator"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text(
            "Use `/cmd-a` and `/cmd-b` for operations.\n"
        )
        (plugin_dir / "Makefile").write_text(
            ".PHONY: help demo-cmd-a demo-cmd-b test-cmd-a test-cmd-b\n"
            "help:\n\t@echo help\n"
            "demo-cmd-a:\n\t@echo a\n"
            "demo-cmd-b:\n\t@echo b\n"
            "test-cmd-a:\n\t@echo ta\n"
            "test-cmd-b:\n\t@echo tb\n"
        )

        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("aggregator")

        assert finding["commands_documented"] == 2
        assert finding["targets_missing"] == 0
        assert finding["coverage_percent"] == 100

    def test_auxiliary_plugin_type(self, tmp_path: Path) -> None:
        """Test analysis of a plugin with no documented commands."""
        plugin_dir = tmp_path / "plugins" / "auxiliary"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text("# Auxiliary\n\nNo commands here.\n")
        (plugin_dir / "Makefile").write_text(".PHONY: help\nhelp:\n\t@echo help\n")

        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("auxiliary")

        assert finding["commands_documented"] == 0
        assert finding["targets_missing"] == 0


class TestCommandOwnership:
    """Only commands the plugin ships require demo and test targets."""

    def _plugin(self, tmp_path: Path, readme: str, owned: tuple = ()) -> Path:
        plugin_dir = tmp_path / "plugins" / "owner"
        (plugin_dir / "commands").mkdir(parents=True)
        for name in owned:
            (plugin_dir / "commands" / f"{name}.md").write_text("# cmd\n")
        (plugin_dir / "README.md").write_text(readme)
        (plugin_dir / "Makefile").write_text(".PHONY: help\nhelp:\n\t@echo help\n")
        return plugin_dir

    def test_builtin_and_foreign_commands_require_no_targets(
        self, tmp_path: Path
    ) -> None:
        """A README naming builtins and other plugins' commands needs nothing.

        GIVEN a README that mentions `/clear` and `/sanctum:pr-review`
        WHEN the plugin ships neither command
        THEN no demo or test target is required for them
        """
        self._plugin(tmp_path, "Run `/clear`, then `/sanctum:pr-review`.\n")

        finding = MakefileDogfooder(root_dir=tmp_path).analyze_plugin("owner")

        assert finding["missing_targets"] == []
        assert finding["coverage_percent"] == 100

    def test_namespaced_own_command_is_parsed_by_its_command_name(
        self, tmp_path: Path
    ) -> None:
        """`/owner:setup` is the plugin's `setup` command, not one named owner.

        GIVEN a README mentioning `/owner:setup` and a commands/setup.md
        WHEN the plugin is analyzed
        THEN the required targets are demo-setup and test-setup
        """
        self._plugin(tmp_path, "Start with `/owner:setup`.\n", owned=("setup",))

        finding = MakefileDogfooder(root_dir=tmp_path).analyze_plugin("owner")

        assert finding["missing_targets"] == ["demo-setup", "test-setup"]

    def test_another_namespace_is_not_owned_even_with_a_same_named_file(
        self, tmp_path: Path
    ) -> None:
        """A command qualified with another plugin's name stays foreign.

        GIVEN commands/setup.md and a README mentioning `/other:setup`
        WHEN the plugin is analyzed
        THEN nothing is required for it
        """
        self._plugin(tmp_path, "See `/other:setup`.\n", owned=("setup",))

        finding = MakefileDogfooder(root_dir=tmp_path).analyze_plugin("owner")

        assert finding["missing_targets"] == []


class TestScoringLogic:
    """Tests for coverage scoring via _calc_coverage and analyze_plugin."""

    def test_essential_targets_scoring(self, tmp_path: Path) -> None:
        """Test that coverage reflects implemented vs missing targets."""
        plugin_dir = tmp_path / "plugins" / "scored"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text(
            "- `/cmd-one`\n- `/cmd-two`\n- `/cmd-three`\n"
        )
        _ship_commands(plugin_dir, "cmd-one", "cmd-two", "cmd-three")
        (plugin_dir / "Makefile").write_text(
            ".PHONY: help demo-cmd-one test-cmd-one\n"
            "help:\n\t@echo help\n"
            "demo-cmd-one:\n\t@echo one\n"
            "test-cmd-one:\n\t@echo test-one\n"
        )

        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("scored")

        # 3 commands documented, 2 targets present for cmd-one, 4 missing for cmd-two/three
        assert finding["commands_documented"] == 3
        assert finding["targets_missing"] > 0
        assert 0 < finding["coverage_percent"] < 100

    def test_markdown_only_auto_credit(self, tmp_path: Path) -> None:
        """Test coverage for plugin with all targets implemented."""
        plugin_dir = tmp_path / "plugins" / "complete"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text("- `/single-cmd`\n")
        (plugin_dir / "Makefile").write_text(
            ".PHONY: help demo-single-cmd test-single-cmd\n"
            "help:\n\t@echo help\n"
            "demo-single-cmd:\n\t@echo demo\n"
            "test-single-cmd:\n\t@echo test\n"
        )

        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("complete")

        assert finding["coverage_percent"] == 100
        assert finding["targets_missing"] == 0

    def test_auxiliary_auto_credit(self, tmp_path: Path) -> None:
        """Test that plugins with zero documented commands get 100% coverage."""
        plugin_dir = tmp_path / "plugins" / "nodocs"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text("# No commands\n\nJust docs.\n")
        (plugin_dir / "Makefile").write_text(".PHONY: help\nhelp:\n\t@echo help\n")

        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("nodocs")

        # No commands means nothing to cover
        assert finding["commands_documented"] == 0
        assert finding["coverage_percent"] == 100


class TestExplainMode:
    """Tests for --explain mode output."""

    def test_explain_mode_outputs_breakdown(self, tmp_path: Path) -> None:
        """Test that explain mode produces a report with findings."""
        plugin_dir = tmp_path / "plugins" / "explained"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text("Use `/check` to verify.\n")
        (plugin_dir / "Makefile").write_text(".PHONY: help\nhelp:\n\t@echo help\n")

        dogfooder = MakefileDogfooder(root_dir=tmp_path, explain=True)
        dogfooder.analyze_all()
        report = dogfooder.generate_report()

        # generate_report returns a formatted string
        assert "Findings by Plugin" in report
        assert "explained:" in report
        assert "Coverage:" in report


class TestVerboseMode:
    """Tests for --verbose mode output."""

    def test_verbose_mode_shows_includes(self, tmp_path: Path) -> None:
        """Test that verbose mode flag is set and analysis still works."""
        plugin_dir = tmp_path / "plugins" / "verboseplugin"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text("Use `/my-tool` here.\n")
        (plugin_dir / "Makefile").write_text(
            ".PHONY: help demo-my-tool\n"
            "help:\n\t@echo help\n"
            "demo-my-tool:\n\t@echo demo\n"
        )

        dogfooder = MakefileDogfooder(root_dir=tmp_path, verbose=True)
        assert dogfooder.verbose is True

        finding = dogfooder.analyze_plugin("verboseplugin")
        assert finding["commands_documented"] == 1


class TestDocumentationCommandExtractor:
    """Tests for DocumentationCommandExtractor class."""

    def test_extract_slash_commands_from_markdown(self, tmp_path: Path) -> None:
        """Test extraction of /-commands from markdown files."""
        # Create test markdown file with slash commands
        test_file = tmp_path / "README.md"
        test_file.write_text(
            """
# Plugin README

## Usage

Use `/update-docs` to update documentation.

Run `/pr-review --dry-run` for PR analysis.

Available commands:
- `/validate-plugin`
- `/test-update`
"""
        )

        extractor = DocumentationCommandExtractor(tmp_path)
        commands = extractor.extract_from_file(test_file)

        # Should extract 4 slash commands
        slash_cmds = [c for c in commands if c["type"] == "slash-command"]
        assert len(slash_cmds) == 4

        # Check first command
        assert slash_cmds[0]["command"] == "update-docs"
        assert slash_cmds[0]["source"] == "README.md"
        assert slash_cmds[0]["line"] == 6  # Line 1 is blank after triple-quote

    def test_extract_cli_invocations(self, tmp_path: Path) -> None:
        """Test extraction of claude CLI invocations."""
        test_file = tmp_path / "docs.md"
        test_file.write_text(
            """
Execute: `claude code-review --file main.py`

Or: ```bash
claude --help
```
"""
        )

        extractor = DocumentationCommandExtractor(tmp_path)
        commands = extractor.extract_from_file(test_file)

        # Should extract 2 CLI invocations
        cli_cmds = [c for c in commands if c["type"] == "cli-invocation"]
        assert len(cli_cmds) == 2

        # Check first invocation
        assert "code-review" in cli_cmds[0]["invocation"]
        assert "--file" in cli_cmds[0]["invocation"]

    def test_handles_empty_files(self, tmp_path: Path) -> None:
        """Test handling of files with no commands."""
        test_file = tmp_path / "EMPTY.md"
        test_file.write_text("# Just a heading\n\nNo commands here.\n")

        extractor = DocumentationCommandExtractor(tmp_path)
        commands = extractor.extract_from_file(test_file)

        assert len(commands) == 0


class TestMakefileSynthesis:
    """Tests for Makefile synthesis and generation."""

    def test_generates_demo_targets(self, tmp_path: Path) -> None:
        """Test generation of demo targets for commands."""
        generator = MakefileTargetGenerator(tmp_path)

        commands = [
            {"type": "slash-command", "command": "update-docs", "args": ""},
            {"type": "slash-command", "command": "pr-review", "args": "--dry-run"},
        ]

        generated = generator.generate_demo_targets("test-plugin", commands)

        # Should generate demo-update-docs and demo-pr-review targets
        assert "demo-update-docs:" in generated
        assert "demo-pr-review:" in generated
        # "test-plugin" has no entry in PLUGIN_TOOLS, so both targets
        # fall to the echo-only branch and must not claim LIVE. The
        # label used to be emitted unconditionally.
        assert "## Print how to run update-docs (informational, runs nothing)" in (
            generated
        )
        assert "LIVE" not in generated

    def test_generates_test_targets(self, tmp_path: Path) -> None:
        """Test generation of test-* targets for slash commands."""
        generator = MakefileTargetGenerator(tmp_path)

        commands = [{"type": "slash-command", "command": "validate", "args": ""}]

        generated = generator.generate_demo_targets("test", commands)

        # Should generate test-validate target
        assert "test-validate:" in generated
        assert "## No automated test for /validate (exits 1)" in generated

    def test_generated_test_targets_do_not_claim_validation(
        self, tmp_path: Path
    ) -> None:
        """The stub echoed "Validating" and exited 0 for an untested command."""
        generator = MakefileTargetGenerator(tmp_path)
        commands = [{"type": "slash-command", "command": "validate", "args": ""}]

        generated = generator.generate_demo_targets("test", commands)

        assert "Validating:" not in generated
        assert "Check:" not in generated
        assert "\t@exit 1\n" in generated

    def test_generates_aggregate_target(self, tmp_path: Path) -> None:
        """Test generation of aggregate demo-{plugin}-commands target."""
        generator = MakefileTargetGenerator(tmp_path)

        commands = [
            {"type": "slash-command", "command": "cmd1", "args": ""},
            {"type": "slash-command", "command": "cmd2", "args": ""},
        ]

        generated = generator.generate_demo_targets("myplugin", commands)

        # Should generate aggregate target
        assert "demo-myplugin-commands:" in generated
        assert "demo-cmd1" in generated
        assert "demo-cmd2" in generated

    def test_uses_live_commands_when_available(self, tmp_path: Path) -> None:
        """Test that plugin-specific live commands are used."""
        generator = MakefileTargetGenerator(tmp_path)

        # conserve plugin has live bloat-scan command
        live_cmd = generator._get_live_command("conserve", "bloat-scan")

        assert live_cmd is not None
        assert "bloat_detector.py" in live_cmd
        assert "--report" in live_cmd


class TestMakefileDogfooderRefactored:
    """Tests for refactored MakefileDogfooder functionality."""

    def test_analyzes_plugin_coverage(self, tmp_path: Path) -> None:
        """Test plugin analysis for dogfood coverage."""
        # Create test plugin structure
        plugin_dir = tmp_path / "plugins" / "testplugin"
        plugin_dir.mkdir(parents=True)

        # Create README with commands
        readme = plugin_dir / "README.md"
        readme.write_text("## Commands\n\n- `/update-docs`\n- `/validate`\n")
        _ship_commands(plugin_dir, "update-docs", "validate")

        # Create Makefile
        makefile = plugin_dir / "Makefile"
        makefile.write_text(
            """
.PHONY: help
help: @echo help

demo-update-docs: ## Demo update-docs
\t@echo demo
"""
        )

        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("testplugin")

        # Should find 2 documented commands
        assert finding["commands_documented"] == 2

        # Should find missing demo-validate and test-validate
        # Note: also expects test-update-docs
        assert finding["targets_missing"] == 3
        assert "demo-validate" in finding["missing_targets"]
        assert "test-validate" in finding["missing_targets"]
        assert "test-update-docs" in finding["missing_targets"]

    def test_filters_duplicate_targets(self, tmp_path: Path) -> None:
        """Test that duplicate targets are filtered out."""
        dogfooder = MakefileDogfooder(root_dir=tmp_path)

        existing_targets = {"target1", "target2", "target3"}

        # Generated content with duplicates
        generated_content = """
target1: ## Target 1 description
\t@echo target1

target4: ## New target
\t@echo target4

target2: ## Target 2 (duplicate)
\t@echo target2
"""

        filtered = dogfooder._filter_duplicate_targets(
            generated_content, existing_targets
        )

        # Should only include target4 (new)
        filtered_text = "\n".join(filtered)
        assert "target4:" in filtered_text
        assert "target1:" not in filtered_text

    def test_finds_phony_block(self, tmp_path: Path) -> None:
        dogfooder = MakefileDogfooder(root_dir=tmp_path)

        makefile_content = """
.PHONY: help test build \\
        validate

help: @echo help
"""

        phony_lines = dogfooder._find_phony_block(makefile_content)

        assert len(phony_lines) == 2
        assert ".PHONY:" in phony_lines[0]
        assert phony_lines[0].strip().endswith("\\")
        assert "validate" in phony_lines[1]

    def test_extracts_phony_targets(self, tmp_path: Path) -> None:
        """Test extraction of .PHONY target names."""
        dogfooder = MakefileDogfooder(root_dir=tmp_path)

        phony_lines = [
            ".PHONY: help test \\",
            "\tvalidate build \\",
            "\tclean",
        ]

        targets = dogfooder._extract_phony_targets(phony_lines)

        # Should extract all targets
        assert "help" in targets
        assert "test" in targets
        assert "validate" in targets
        assert "build" in targets
        assert "clean" in targets


class TestIntegrationWorkflows:
    """Integration tests for complete workflows."""

    @pytest.mark.integration
    def test_full_dogfooding_workflow(self, tmp_path: Path) -> None:
        """Test complete workflow from doc extraction to makefile generation."""
        # Setup test plugin
        plugin_dir = tmp_path / "plugins" / "testplugin"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text(
            """
## Commands

- `/update-docs` - Update documentation
- `/validate` - Validate plugin structure
"""
        )
        _ship_commands(plugin_dir, "update-docs", "validate")

        (plugin_dir / "Makefile").write_text(
            """
.PHONY: help
help: @echo help
"""
        )

        # Run dogfooder
        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("testplugin")

        # Generate targets
        generated = dogfooder.generate_missing_targets("testplugin", finding)

        # Apply to Makefile
        success = dogfooder.apply_targets_to_makefile(
            "testplugin", finding, generated, dry_run=False
        )

        assert success

        # Verify Makefile was updated
        makefile_content = (plugin_dir / "Makefile").read_text()
        assert "demo-update-docs:" in makefile_content

    @pytest.mark.integration
    def test_qa_catches_missing_targets(self, tmp_path: Path) -> None:
        """Test that QA identifies documented commands without targets."""
        # Create plugin with documented but unimplemented commands
        plugin_dir = tmp_path / "plugins" / "incomplete"
        plugin_dir.mkdir(parents=True)

        (plugin_dir / "README.md").write_text(
            """
## Features

- `/feature-one` - Does something
- `/feature-two` - Does something else
"""
        )
        _ship_commands(plugin_dir, "feature-one", "feature-two")

        # Empty Makefile
        (plugin_dir / "Makefile").write_text(".PHONY: help\n")

        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        dogfooder.analyze_all()

        # Should report missing targets
        findings = dogfooder.report["findings"]
        incomplete = [f for f in findings if f["plugin"] == "incomplete"][0]

        assert incomplete["targets_missing"] > 0
        assert incomplete["coverage_percent"] < 100
