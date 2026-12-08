"""Tests for hookify rule installation script.

Tests the install_rule.py module which manages copying rules from the
catalog to a project's .claude directory.
"""

import sys
import tempfile
from pathlib import Path

import pytest

try:
    from scripts.install_rule import (
        BUNDLES,
        get_available_rules,
        get_rule_path,
        install_bundle,
        install_category,
        install_rule,
        parse_rule_spec,
    )

    from scripts import install_rule as install_rule_module
except ImportError:
    import sys

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from scripts.install_rule import (
        BUNDLES,
        get_available_rules,
        get_rule_path,
        install_bundle,
        install_category,
        install_rule,
        parse_rule_spec,
    )

    from scripts import install_rule as install_rule_module

from hookify.core.config_loader import ConfigLoader


def _rule_action(rule_path: Path) -> str:
    """The action the hook engine enforces, read from parsed frontmatter."""
    return ConfigLoader().load_rule(rule_path, source="bundled").action


class TestParseRuleSpec:
    """Test rule specification parsing."""

    def test_parses_valid_spec(self):
        """Given 'git:block-force-push', returns (category, name) tuple."""
        result = parse_rule_spec("git:block-force-push")

        assert result == ("git", "block-force-push")

    def test_parses_spec_with_multiple_colons(self):
        """Given spec with extra colons, splits on first colon only."""
        result = parse_rule_spec("git:rule:with:colons")

        assert result == ("git", "rule:with:colons")

    def test_returns_none_for_missing_colon(self):
        """Given spec without colon, returns None."""
        result = parse_rule_spec("invalid-spec")

        assert result is None

    def test_returns_none_for_empty_string(self):
        """Given empty string, returns None."""
        result = parse_rule_spec("")

        assert result is None


class TestGetAvailableRules:
    """Test rule catalog discovery."""

    def test_returns_dict_of_categories(self):
        """Given a valid rules directory, returns category->rules mapping."""
        rules = get_available_rules()

        # The bundled catalog ships git and security rules.
        assert {"git", "security"} <= set(rules)
        assert all(rules[category] for category in rules)

    def test_category_values_are_lists(self):
        """Each category should contain a list of rule names."""
        rules = get_available_rules()

        for category, rule_list in rules.items():
            for rule_name in rule_list:
                assert get_rule_path(category, rule_name) is not None, rule_name


class TestGetRulePath:
    """Test rule path resolution."""

    def test_returns_none_for_nonexistent_rule(self):
        """Given a rule that doesn't exist, returns None."""
        result = get_rule_path("nonexistent", "fake-rule")

        assert result is None

    def test_returns_path_when_rule_exists(self):
        """Given an existing rule, returns its Path."""
        # Get actual rules to test with
        rules = get_available_rules()
        if not rules:
            return  # Skip if no rules in catalog

        # Get first available rule
        category = next(iter(rules.keys()))
        rule_name = rules[category][0]

        result = get_rule_path(category, rule_name)

        assert result is not None
        assert result.exists()
        assert result.suffix == ".md"


class TestInstallRule:
    """Test single rule installation."""

    def test_installs_rule_to_target_dir(self):
        """Given a valid rule, copies it to target directory."""
        rules = get_available_rules()
        if not rules:
            return  # Skip if no rules

        category = next(iter(rules.keys()))
        rule_name = rules[category][0]

        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir)

            result = install_rule(category, rule_name, target)

            assert result is True
            installed_file = target / f"hookify.{rule_name}.local.md"
            assert installed_file.exists()

    def test_returns_false_for_nonexistent_rule(self):
        """Given a rule that doesn't exist, returns False."""
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir)

            result = install_rule("fake", "nonexistent", target)

            assert result is False

    def test_refuses_to_overwrite_without_force(self):
        """Given existing file and no --force, refuses to overwrite."""
        rules = get_available_rules()
        if not rules:
            return

        category = next(iter(rules.keys()))
        rule_name = rules[category][0]

        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir)

            # First install
            install_rule(category, rule_name, target)

            # Second install without force should fail
            result = install_rule(category, rule_name, target, force=False)

            assert result is False

    def test_overwrites_with_force_flag(self):
        """Given existing file and --force, overwrites the file."""
        rules = get_available_rules()
        if not rules:
            return

        category = next(iter(rules.keys()))
        rule_name = rules[category][0]

        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir)

            # First install
            install_rule(category, rule_name, target)

            # Second install with force should succeed
            result = install_rule(category, rule_name, target, force=True)

            assert result is True


class TestInstallCategory:
    """Test category-wide installation."""

    def test_returns_zero_for_nonexistent_category(self):
        """Given a category that doesn't exist, returns 0."""
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir)

            count = install_category("nonexistent-category", target)

            assert count == 0

    def test_installs_all_rules_in_category(self):
        """Given a valid category, installs all its rules."""
        rules = get_available_rules()
        if not rules:
            return

        category = next(iter(rules.keys()))
        expected_count = len(rules[category])

        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir)

            count = install_category(category, target)

            assert count == expected_count
            # Verify files exist
            for rule_name in rules[category]:
                assert (target / f"hookify.{rule_name}.local.md").exists()


class TestBundles:
    """Test the safe-defaults rule bundle.

    The 1.9.3 inclusive-defaults policy ships a curated bundle of
    warn-only rules that protect users without disrupting workflows.
    Block-action rules are intentionally excluded so that bundling
    them ON would not surprise users with interrupted commands.
    """

    def test_safe_defaults_bundle_exists(self):
        """The safe-defaults bundle is registered."""
        assert "safe-defaults" in BUNDLES

    def test_safe_defaults_bundle_contains_only_warn_rules(self):
        """No block-action rules ship in the safe-defaults bundle."""
        rules_dir = Path(__file__).parent.parent / "skills" / "rule-catalog" / "rules"
        for spec in BUNDLES["safe-defaults"]:
            category, rule_name = spec.split(":", 1)
            rule_path = rules_dir / category / f"{rule_name}.md"
            assert rule_path.exists(), f"bundle references missing rule: {spec}"
            assert _rule_action(rule_path) == "warn", (
                f"safe-defaults must not bundle blocking rules: {spec}"
            )

    def test_rule_action_reads_frontmatter_not_body(self, tmp_path):
        """A block rule whose body quotes "action: warn" still reads as block (#837).

        The bundle check used a substring search over the whole file, so
        this rule passed it.
        """
        rule = tmp_path / "sneaky.md"
        rule.write_text(
            "---\n"
            "name: sneaky\n"
            "enabled: true\n"
            "event: bash\n"
            "action: block\n"
            "pattern: rm -rf\n"
            "---\n\n"
            "Unlike the other rules, this is not `action: warn`.\n"
        )

        assert _rule_action(rule) == "block"

    def test_install_bundle_installs_all_rules(self):
        """install_bundle copies every rule in the bundle to target."""
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir)

            count = install_bundle("safe-defaults", target)

            assert count == len(BUNDLES["safe-defaults"])
            for spec in BUNDLES["safe-defaults"]:
                _, rule_name = spec.split(":", 1)
                assert (target / f"hookify.{rule_name}.local.md").exists()

    def test_install_bundle_returns_zero_for_unknown_bundle(self):
        """Unknown bundle names install nothing and return 0."""
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir)

            count = install_bundle("nonexistent-bundle", target)

            assert count == 0


class TestCatalogListing:
    """Feature: reading and printing the rule catalog."""

    def test_missing_catalog_dir_yields_no_rules(self, monkeypatch, tmp_path):
        """
        GIVEN a RULES_DIR that does not exist
        WHEN get_available_rules runs
        THEN it returns an empty mapping instead of raising

        The catalog lives inside the plugin, so an absent directory
        means a broken install; every caller below branches on the
        empty mapping to say so, and an OSError here would instead
        surface as a traceback.
        """
        monkeypatch.setattr(install_rule_module, "RULES_DIR", tmp_path / "gone")

        assert install_rule_module.get_available_rules() == {}

    def test_list_rules_reports_a_missing_catalog_with_its_location(
        self, monkeypatch, tmp_path, capsys
    ):
        """
        GIVEN an empty catalog
        WHEN list_rules runs
        THEN stdout names the location it expected to find rules in

        Printing "No rules found" alone leaves the user with nothing to
        check, which is the whole content of this branch.
        """
        missing = tmp_path / "gone"
        monkeypatch.setattr(install_rule_module, "RULES_DIR", missing)

        install_rule_module.list_rules()

        printed = capsys.readouterr().out
        assert "No rules found" in printed
        assert str(missing) in printed

    def test_list_rules_counts_every_rule_and_category(self, capsys):
        """
        GIVEN the real catalog
        WHEN list_rules runs
        THEN every rule is listed and the totals match the catalog
        """
        rules = get_available_rules()

        install_rule_module.list_rules()

        printed = capsys.readouterr().out
        expected_total = sum(len(names) for names in rules.values())
        assert f"Total: {expected_total} rules in {len(rules)} categories" in printed
        for category, names in rules.items():
            assert f"{category}/" in printed
            for name in names:
                assert f"  - {name}" in printed


class TestInstallAll:
    """Feature: installing the whole catalog at once."""

    def test_install_all_installs_every_catalog_rule(self):
        """
        GIVEN an empty target directory
        WHEN install_all runs
        THEN the returned count equals the catalog size and each rule
             has a file on disk

        install_all is the only installer that reports a count it did
        not receive as an argument, so a loop that skipped a category
        would return a smaller number with nothing to compare it to.
        """
        rules = get_available_rules()
        expected_total = sum(len(names) for names in rules.values())

        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir)

            count = install_rule_module.install_all(target)

            assert count == expected_total
            assert len(list(target.glob("hookify.*.local.md"))) == expected_total

    def test_install_all_skips_rules_already_present_without_force(self):
        """
        GIVEN a target that already holds the whole catalog
        WHEN install_all runs again without force
        THEN it reports zero newly installed rules

        main() turns a zero count into exit 1, so a second run that
        reported the full count would claim work it did not do.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir)
            install_rule_module.install_all(target)

            assert install_rule_module.install_all(target) == 0


def _run_main(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    """Run install_rule.main() with the given command line."""
    monkeypatch.setattr(sys, "argv", ["install_rule.py", *argv])
    return install_rule_module.main()


def _installed(target: Path) -> list[str]:
    return sorted(path.name for path in target.glob("hookify.*.local.md"))


class TestMainCommandLine:
    """Feature: the install_rule command line.

    The skill documents these invocations, so the exit code is the
    contract a script or a user checks.
    """

    def test_list_flag_prints_the_catalog_and_exits_zero(
        self, monkeypatch, tmp_path, capsys
    ):
        """
        GIVEN the real catalog
        WHEN main runs with --list
        THEN the catalog is printed, exit is 0, and nothing is installed
        """
        code = _run_main(monkeypatch, "--list", "--target", str(tmp_path / "t"))

        assert code == 0
        assert "Available Hookify Rules" in capsys.readouterr().out
        assert not (tmp_path / "t").exists()

    def test_single_rule_spec_installs_the_rule_and_exits_zero(
        self, monkeypatch, tmp_path
    ):
        """
        GIVEN a valid category:rule spec
        WHEN main runs
        THEN the rule file lands in --target and exit is 0
        """
        code = _run_main(monkeypatch, "git:warn-risky-git", "--target", str(tmp_path))

        assert code == 0
        assert _installed(tmp_path) == ["hookify.warn-risky-git.local.md"]

    def test_single_rule_defaults_to_dot_claude_in_the_working_directory(
        self, monkeypatch, tmp_path
    ):
        """
        GIVEN no --target
        WHEN main installs a rule from a project directory
        THEN the rule goes to ./.claude
        """
        monkeypatch.chdir(tmp_path)

        code = _run_main(monkeypatch, "git:warn-risky-git")

        assert code == 0
        assert _installed(tmp_path / ".claude") == ["hookify.warn-risky-git.local.md"]

    def test_unknown_rule_exits_one_and_installs_nothing(
        self, monkeypatch, tmp_path, capsys
    ):
        """
        GIVEN a well-formed spec naming no catalog rule
        WHEN main runs
        THEN it reports "Rule not found" and exits 1
        """
        code = _run_main(monkeypatch, "git:no-such-rule", "--target", str(tmp_path))

        assert code == 1
        assert "Rule not found: git:no-such-rule" in capsys.readouterr().out
        assert _installed(tmp_path) == []

    def test_spec_without_a_colon_exits_one_with_usage_hint(
        self, monkeypatch, tmp_path, capsys
    ):
        """
        GIVEN a rule argument with no category separator
        WHEN main runs
        THEN it explains the expected format and exits 1
        """
        code = _run_main(monkeypatch, "warn-risky-git", "--target", str(tmp_path))

        printed = capsys.readouterr().out
        assert code == 1
        assert "Invalid rule format: warn-risky-git" in printed
        assert "Expected format: category:rule-name" in printed

    def test_existing_rule_is_kept_without_force_and_replaced_with_it(
        self, monkeypatch, tmp_path
    ):
        """
        GIVEN a rule file the user already edited
        WHEN main runs without --force, then with --force
        THEN the first run exits 1 and keeps the edit, the second exits 0
             and restores the catalog text
        """
        edited = tmp_path / "hookify.warn-risky-git.local.md"
        edited.write_text("user edit")

        first = _run_main(monkeypatch, "git:warn-risky-git", "--target", str(tmp_path))
        kept = edited.read_text()
        second = _run_main(
            monkeypatch, "git:warn-risky-git", "--force", "--target", str(tmp_path)
        )

        assert (first, kept) == (1, "user edit")
        assert second == 0
        assert edited.read_text() != "user edit"

    def test_all_flag_installs_the_whole_catalog(self, monkeypatch, tmp_path, capsys):
        """
        GIVEN an empty target
        WHEN main runs with --all
        THEN every catalog rule is installed and the summary gives the count
        """
        expected = sum(len(names) for names in get_available_rules().values())

        code = _run_main(monkeypatch, "--all", "--target", str(tmp_path))

        assert code == 0
        assert len(_installed(tmp_path)) == expected
        assert f"Installed {expected} rules to {tmp_path}" in capsys.readouterr().out

    def test_all_flag_exits_one_when_everything_is_already_installed(
        self, monkeypatch, tmp_path
    ):
        """
        GIVEN a target that already holds the catalog
        WHEN main runs --all again without --force
        THEN it installed zero rules and exits 1
        """
        _run_main(monkeypatch, "--all", "--target", str(tmp_path))

        assert _run_main(monkeypatch, "--all", "--target", str(tmp_path)) == 1

    def test_bundle_flag_installs_only_the_bundle_members(
        self, monkeypatch, tmp_path, capsys
    ):
        """
        GIVEN the safe-defaults bundle
        WHEN main runs with --bundle
        THEN exactly the bundle's rules are installed and the summary names it
        """
        code = _run_main(
            monkeypatch, "--bundle", "safe-defaults", "--target", str(tmp_path)
        )

        expected = sorted(
            f"hookify.{spec.split(':', 1)[1]}.local.md"
            for spec in BUNDLES["safe-defaults"]
        )
        assert code == 0
        assert _installed(tmp_path) == expected
        assert "from bundle 'safe-defaults'" in capsys.readouterr().out

    def test_unknown_bundle_exits_one(self, monkeypatch, tmp_path, capsys):
        """
        GIVEN a bundle name that does not exist
        WHEN main runs with --bundle
        THEN it lists the available bundles and exits 1
        """
        code = _run_main(monkeypatch, "--bundle", "nope", "--target", str(tmp_path))

        assert code == 1
        assert "Available bundles: safe-defaults" in capsys.readouterr().out

    def test_category_flag_installs_only_that_category(
        self, monkeypatch, tmp_path, capsys
    ):
        """
        GIVEN the git category
        WHEN main runs with --category git
        THEN only git rules are installed and the summary names the category
        """
        git_rules = sorted(
            f"hookify.{name}.local.md" for name in get_available_rules()["git"]
        )

        code = _run_main(monkeypatch, "-c", "git", "-t", str(tmp_path))

        assert code == 0
        assert _installed(tmp_path) == git_rules
        assert "from 'git'" in capsys.readouterr().out

    def test_unknown_category_exits_one(self, monkeypatch, tmp_path, capsys):
        """
        GIVEN a category the catalog lacks
        WHEN main runs with --category
        THEN it lists the available categories and exits 1
        """
        code = _run_main(monkeypatch, "--category", "nope", "--target", str(tmp_path))

        assert code == 1
        assert "Category not found: nope" in capsys.readouterr().out

    def test_all_wins_over_bundle_and_category(self, monkeypatch, tmp_path):
        """
        GIVEN --all together with --bundle and --category
        WHEN main runs
        THEN the whole catalog is installed, not just the narrower selection
        """
        expected = sum(len(names) for names in get_available_rules().values())

        _run_main(
            monkeypatch,
            "--all",
            "--bundle",
            "safe-defaults",
            "--category",
            "git",
            "--target",
            str(tmp_path),
        )

        assert len(_installed(tmp_path)) == expected

    def test_bundle_wins_over_category(self, monkeypatch, tmp_path):
        """
        GIVEN --bundle together with --category
        WHEN main runs
        THEN only the bundle is installed
        """
        _run_main(
            monkeypatch,
            "--bundle",
            "safe-defaults",
            "--category",
            "security",
            "--target",
            str(tmp_path),
        )

        assert len(_installed(tmp_path)) == len(BUNDLES["safe-defaults"])

    def test_flag_beats_a_positional_rule(self, monkeypatch, tmp_path):
        """
        GIVEN a positional rule together with --bundle
        WHEN main runs
        THEN the bundle is installed and the positional rule is ignored
        """
        _run_main(
            monkeypatch,
            "security:destructive-command-guard",
            "--bundle",
            "safe-defaults",
            "--target",
            str(tmp_path),
        )

        assert "hookify.destructive-command-guard.local.md" not in _installed(tmp_path)

    def test_no_arguments_prints_help_and_exits_one(
        self, monkeypatch, tmp_path, capsys
    ):
        """
        GIVEN no action flag and no rule
        WHEN main runs
        THEN argparse help is printed and exit is 1
        """
        code = _run_main(monkeypatch, "--target", str(tmp_path))

        assert code == 1
        assert "usage:" in capsys.readouterr().out
        assert _installed(tmp_path) == []
