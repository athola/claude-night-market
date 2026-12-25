"""Tests for update_versions.py script."""

import importlib.util
import os
import sys
import tempfile
from pathlib import Path

# Load the script as a module
script_path = Path(__file__).parent.parent / "scripts" / "update_versions.py"
spec = importlib.util.spec_from_file_location("update_versions", script_path)
assert spec is not None
assert spec.loader is not None
update_versions = importlib.util.module_from_spec(spec)
sys.modules["update_versions"] = update_versions
spec.loader.exec_module(update_versions)


def test_find_version_files():
    """Test that version files are found correctly."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)

        # Create test structure
        (root / "pyproject.toml").write_text('version = "1.0.0"')
        (root / "plugin1").mkdir()
        (root / "plugin1" / "pyproject.toml").write_text('version = "1.0.0"')
        (root / "plugin1" / "hooks").mkdir()
        (root / "plugin1" / "hooks" / "pyproject.toml").write_text('version = "1.0.0"')

        # Create excluded directories
        (root / ".venv").mkdir()
        (root / ".venv" / "pyproject.toml").write_text('version = "9.9.9"')
        (root / ".uv-cache").mkdir()
        (root / ".uv-cache" / "pyproject.toml").write_text('version = "9.9.9"')
        (root / "node_modules").mkdir()
        (root / "node_modules" / "package.json").write_text('{"version": "9.9.9"}')
        (root / "target").mkdir()
        (root / "target" / "Cargo.toml").write_text('version = "9.9.9"')

        # Default behavior: exclude cache directories
        files = update_versions.find_version_files(root, include_cache=False)

        # Should find 3 files (root, plugin1, plugin1/hooks)
        assert len(files) == 3

        # Should not include cache directories
        assert all(".venv" not in str(f) for f in files)
        assert all(".uv-cache" not in str(f) for f in files)
        assert all("node_modules" not in str(f) for f in files)
        assert all("target" not in str(f) for f in files)


def test_find_version_files_include_cache():
    """Test that --include-cache flag works."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)

        # Create test structure
        (root / "pyproject.toml").write_text('version = "1.0.0"')
        (root / ".venv").mkdir()
        (root / ".venv" / "pyproject.toml").write_text('version = "9.9.9"')

        # With include_cache=True, should find both
        files = update_versions.find_version_files(root, include_cache=True)
        assert len(files) == 2
        assert any(".venv" in str(f) for f in files)


def test_update_pyproject_version():
    """Test pyproject.toml version updating."""
    content = """[project]
name = "test"
version = "1.0.0"
description = "test"
"""

    updated = update_versions.update_pyproject_version(content, "2.0.0")

    assert 'version = "2.0.0"' in updated
    assert 'version = "1.0.0"' not in updated


def test_update_pyproject_version_handles_cargo_toml_format():
    """update_pyproject_version works for Cargo.toml (same TOML version field)."""
    content = """[package]
name = "test"
version = "1.0.0"
edition = "2021"
"""

    updated = update_versions.update_pyproject_version(content, "2.0.0")

    assert 'version = "2.0.0"' in updated
    assert 'version = "1.0.0"' not in updated


def test_update_package_json_version():
    """Test package.json version updating."""
    content = """{
  "name": "test",
  "version": "1.0.0",
  "description": "test"
}
"""

    updated = update_versions.update_package_json_version(content, "2.0.0")

    assert '"version": "2.0.0"' in updated
    assert '"version": "1.0.0"' not in updated


def test_update_version_file_pyproject():
    """Test updating a pyproject.toml file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        file_path = Path(tmpdir) / "pyproject.toml"
        file_path.write_text('version = "1.0.0"')

        # Dry run should not modify file
        result = update_versions.update_version_file(file_path, "2.0.0", dry_run=True)
        assert result is True
        assert 'version = "1.0.0"' in file_path.read_text()

        # Real run should modify file
        result = update_versions.update_version_file(file_path, "2.0.0", dry_run=False)
        assert result is True
        assert 'version = "2.0.0"' in file_path.read_text()


def test_nested_hooks_directory():
    """Test that nested hooks directories are found (memory-palace case)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)

        # Create memory-palace structure
        mp = root / "plugins" / "memory-palace"
        mp.mkdir(parents=True)
        (mp / "pyproject.toml").write_text('version = "1.2.3"')

        hooks = mp / "hooks"
        hooks.mkdir()
        (hooks / "pyproject.toml").write_text('version = "1.0.1"')

        files = update_versions.find_version_files(root, include_cache=False)

        # Should find both files
        assert len(files) == 2
        assert any("memory-palace/pyproject.toml" in str(f) for f in files)
        assert any("memory-palace/hooks/pyproject.toml" in str(f) for f in files)


def test_update_package_json_version_handles_plugin_json():
    """update_package_json_version works for plugin.json (same JSON shape)."""
    content = '{\n  "name": "x",\n  "version": "1.0.0",\n  "x": 1\n}\n'
    updated = update_versions.update_package_json_version(content, "9.8.7")
    assert '"version": "9.8.7"' in updated
    assert '"version": "1.0.0"' not in updated


def test_update_init_py_version():
    """__version__ = "X" in a Python module is line-anchored."""
    content = (
        '"""Module docstring."""\n'
        '__version__ = "1.2.3"\n'
        'OTHER = "1.2.3"\n'  # only __version__ should change
    )
    updated = update_versions.update_init_py_version(content, "9.0.0")
    assert '__version__ = "9.0.0"' in updated
    # Ensure we did not touch the unrelated string
    assert 'OTHER = "1.2.3"' in updated


def test_update_openpackage_version_unquoted():
    """openpackage.yml accepts unquoted YAML versions."""
    content = "name: foo\nversion: 1.0.0\nrest: bar\n"
    updated = update_versions.update_openpackage_version(content, "2.0.0")
    assert "version: 2.0.0" in updated
    assert "version: 1.0.0" not in updated


def test_update_openpackage_version_quoted():
    """openpackage.yml also accepts double-quoted values."""
    content = 'name: foo\nversion: "1.0.0"\n'
    updated = update_versions.update_openpackage_version(content, "2.0.0")
    assert "version: 2.0.0" in updated


def test_update_version_file_dispatches_by_filename():
    """update_version_file routes to the right per-format updater."""
    cases = [
        ("Cargo.toml", 'name = "x"\nversion = "1.0.0"\n', '"2.0.0"'),
        ("package.json", '{"name":"x","version":"1.0.0"}', '"2.0.0"'),
        ("plugin.json", '{"version":"1.0.0"}', '"2.0.0"'),
        ("metadata.json", '{"version":"1.0.0"}', '"2.0.0"'),
        ("marketplace.json", '{"version":"1.0.0"}', '"2.0.0"'),
        ("__init__.py", '__version__ = "1.0.0"\n', '"2.0.0"'),
        ("openpackage.yml", "version: 1.0.0\n", "2.0.0"),
    ]
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        for name, content, expected_token in cases:
            p = root / name
            p.write_text(content)
            assert update_versions.update_version_file(p, "2.0.0", dry_run=False), name
            assert expected_token in p.read_text(), name


def test_update_version_file_no_change_returns_false():
    """An unmatched filename leaves the file untouched and reports False."""
    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir) / "random.cfg"
        original = "version = '1.0.0'\n"
        p.write_text(original)
        assert update_versions.update_version_file(p, "2.0.0", dry_run=False) is False
        assert p.read_text() == original


def test_update_version_file_raises_on_unreadable_file():
    """A file that cannot be read is an error, not "no change"."""
    bogus = Path("/nonexistent/sanctum/bogus_pyproject.toml")
    try:
        update_versions.update_version_file(bogus, "2.0.0", dry_run=True)
    except OSError:
        return
    raise AssertionError("expected OSError")


def test_main_exits_1_and_names_the_file_it_could_not_update(
    monkeypatch, capsys, tmp_path
):
    """A partial bump must not report success to the shell or CI."""
    (tmp_path / "pyproject.toml").write_bytes(b'version = "1.0.0"\n\xff\n')
    (tmp_path / "package.json").write_text('{"version": "1.0.0"}\n')
    monkeypatch.setattr(
        sys, "argv", ["update_versions.py", "2.0.0", "--root", str(tmp_path)]
    )

    assert update_versions.main() == 1
    err = capsys.readouterr().err
    assert "pyproject.toml" in err
    assert (tmp_path / "package.json").read_text() == '{"version": "2.0.0"}\n'


def test_excluded_names_above_the_root_do_not_hide_its_files(tmp_path):
    """Only path parts below --root are matched against the exclusions."""
    for ancestor in ("build", "templates", "worktrees"):
        root = tmp_path / ancestor / "repo"
        root.mkdir(parents=True)
        (root / "pyproject.toml").write_text('version = "1.0.0"\n')
        files = update_versions.find_version_files(root, include_cache=False)
        assert root / "pyproject.toml" in files, ancestor


def test_main_invalid_version_returns_1(monkeypatch, capsys):
    """main() rejects a non-semver argument with stderr message and exit 1."""
    monkeypatch.setattr(sys, "argv", ["update_versions.py", "not-a-version"])
    rc = update_versions.main()
    assert rc == 1
    err = capsys.readouterr().err
    assert "Invalid version format" in err


def test_main_missing_root_returns_1(monkeypatch, capsys):
    """main() rejects a non-existent --root with stderr message and exit 1."""
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "update_versions.py",
            "1.2.3",
            "--root",
            "/path/that/should/not/exist/sanctum-test",
        ],
    )
    rc = update_versions.main()
    assert rc == 1
    err = capsys.readouterr().err
    assert "does not exist" in err


def test_main_dry_run_reports_files_without_modifying(monkeypatch, capsys):
    """main --dry-run lists files and emits the dry-run banner."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        target = root / "pyproject.toml"
        target.write_text('version = "1.0.0"\n')

        monkeypatch.setattr(
            sys,
            "argv",
            [
                "update_versions.py",
                "2.0.0",
                "--root",
                str(root),
                "--dry-run",
            ],
        )
        rc = update_versions.main()
        assert rc == 0
        out = capsys.readouterr().out
        assert "DRY RUN" in out
        assert "Would update" in out
        # File must remain unchanged on dry run
        assert 'version = "1.0.0"' in target.read_text()


def test_main_apply_updates_real_file(monkeypatch, capsys):
    """main() without --dry-run writes new versions to disk."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        target = root / "pyproject.toml"
        target.write_text('version = "1.0.0"\n')

        monkeypatch.setattr(
            sys,
            "argv",
            ["update_versions.py", "2.0.0", "--root", str(root)],
        )
        rc = update_versions.main()
        assert rc == 0
        out = capsys.readouterr().out
        assert "Updated" in out
        assert 'version = "2.0.0"' in target.read_text()


def test_main_no_files_found_returns_0(monkeypatch, capsys):
    """An empty repo prints "No version files" and exits 0."""
    with tempfile.TemporaryDirectory() as tmpdir:
        monkeypatch.setattr(
            sys,
            "argv",
            ["update_versions.py", "2.0.0", "--root", tmpdir],
        )
        rc = update_versions.main()
        assert rc == 0
        out = capsys.readouterr().out
        assert "No version files found" in out


def test_main_include_cache_emits_warning(monkeypatch, capsys):
    """--include-cache adds a cache-directory warning."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "pyproject.toml").write_text('version = "1.0.0"\n')
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "update_versions.py",
                "2.0.0",
                "--root",
                str(root),
                "--include-cache",
                "--dry-run",
            ],
        )
        rc = update_versions.main()
        assert rc == 0
        out = capsys.readouterr().out
        assert "Searching cache directories" in out


def test_init_py_skipped_when_no_dunder_version():
    """find_version_files skips __init__.py without __version__."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        # __init__.py without __version__ should be excluded
        empty_init = root / "pkg" / "__init__.py"
        empty_init.parent.mkdir()
        empty_init.write_text('"""empty package."""\n')
        # __init__.py with __version__ should be included
        keeper = root / "pkg2" / "__init__.py"
        keeper.parent.mkdir()
        keeper.write_text('__version__ = "1.0.0"\n')

        files = update_versions.find_version_files(root)
        assert empty_init not in files
        assert keeper in files


def test_update_version_field_toml_style():
    """update_version_field with toml style matches pyproject/cargo pattern."""
    content = '[package]\nname = "x"\nversion = "1.0.0"\n'
    result = update_versions.update_version_field(content, "version", "2.3.4")
    assert 'version = "2.3.4"' in result
    assert 'version = "1.0.0"' not in result


def test_update_version_field_json_style():
    """update_version_field with json_style=True matches package.json pattern."""
    content = '{"name":"x","version":"1.0.0"}'
    result = update_versions.update_version_field(
        content, "version", "2.3.4", json_style=True
    )
    assert '"version": "2.3.4"' in result
    assert '"version":"1.0.0"' not in result


def test_update_version_field_toml_line_anchored():
    """TOML update must be line-anchored so mid-value strings are not matched."""
    content = 'name = "version = \\"1.0.0\\""\nversion = "1.0.0"\n'
    result = update_versions.update_version_field(content, "version", "9.0.0")
    assert result.count("9.0.0") == 1


def test_update_pyproject_delegates_to_generic():
    """update_pyproject_version produces the same result as update_version_field."""
    content = 'version = "1.0.0"\n'
    assert update_versions.update_pyproject_version(
        content, "5.0.0"
    ) == update_versions.update_version_field(content, "version", "5.0.0")


def test_update_package_json_delegates_to_generic():
    """update_package_json_version produces same result as generic json_style."""
    content = '{"version":"1.0.0"}'
    assert update_versions.update_package_json_version(
        content, "5.0.0"
    ) == update_versions.update_version_field(
        content, "version", "5.0.0", json_style=True
    )


def test_scaffold_templates_are_never_collected():
    """Version files inside templates/ are scaffolding, not this repo's version.

    Given a template directory holding a starter __init__.py,
    When version files are collected,
    Then the template is excluded.

    A template's __version__ is the starting version of a project the
    tool will later generate. Bumping it makes every scaffolded project
    claim this repo's version.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "pyproject.toml").write_text('version = "1.0.0"')
        tpl = root / "templates" / "python"
        tpl.mkdir(parents=True)
        (tpl / "__init__.py").write_text('__version__ = "0.1.0"')
        (tpl / "pyproject.toml").write_text('version = "0.1.0"')

        found = update_versions.find_version_files(root)
        names = {p.relative_to(root).as_posix() for p in found}

        assert "pyproject.toml" in names, "real version files must still be found"
        assert not [n for n in names if n.startswith("templates/")], (
            f"templates/ must be excluded, got: {sorted(names)}"
        )


def test_scaffold_exclusion_survives_include_cache():
    """--include-cache must not re-enable template rewriting.

    Given the caller passes include_cache=True to reach into venvs,
    When version files are collected,
    Then templates/ is still excluded.

    Cache exclusion is a noise filter the caller may waive. Scaffold
    exclusion is a correctness invariant that no flag should override.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        tpl = root / "templates" / "python"
        tpl.mkdir(parents=True)
        (tpl / "__init__.py").write_text('__version__ = "0.1.0"')

        found = update_versions.find_version_files(root, include_cache=True)
        assert not found, f"templates must stay excluded, got: {found}"


def test_non_template_paths_are_not_over_excluded():
    """Only a literal templates/ path component is excluded.

    Guards against a substring match that would also drop a legitimate
    directory such as templates_generator/ or my-templates-lib/.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        for d in ("templates_generator", "my-templates-lib"):
            (root / d).mkdir()
            (root / d / "pyproject.toml").write_text('version = "1.0.0"')

        names = {
            p.relative_to(root).as_posix()
            for p in update_versions.find_version_files(root)
        }
        assert names == {
            "templates_generator/pyproject.toml",
            "my-templates-lib/pyproject.toml",
        }, f"over-excluded: {sorted(names)}"


def test_attune_python_template_stays_at_its_own_version():
    """Regression guard for the real file this bug would have corrupted."""
    repo_root = Path(__file__).resolve().parents[3]
    template = repo_root / "plugins/attune/templates/python/__init__.py"
    if not template.is_file():
        return
    assert '__version__ = "0.1.0"' in template.read_text(encoding="utf-8"), (
        "attune's python scaffold must keep its own starting version"
    )
    assert template not in update_versions.find_version_files(repo_root)


def test_update_version_field_toml_leaves_dependency_tables_alone():
    """A `version =` line under [dependencies.x] is the dependency's, not ours."""
    content = (
        '[package]\nname = "x"\nversion = "1.0.0"\n\n'
        '[dependencies.serde]\nversion = "1.0.200"\n'
    )
    result = update_versions.update_version_field(content, "version", "2.0.0")
    assert '[package]\nname = "x"\nversion = "2.0.0"' in result
    assert '[dependencies.serde]\nversion = "1.0.200"' in result


def test_update_version_field_toml_updates_project_table_only():
    """pyproject [project] is the repo's version; tool tables are not."""
    content = (
        '[project]\nname = "x"\nversion = "1.0.0"\n\n[tool.other]\nversion = "0.5.0"\n'
    )
    result = update_versions.update_version_field(content, "version", "2.0.0")
    assert '[project]\nname = "x"\nversion = "2.0.0"' in result
    assert '[tool.other]\nversion = "0.5.0"' in result


if __name__ == "__main__":
    # Run tests
    test_find_version_files()
    test_find_version_files_include_cache()
    test_update_pyproject_version()
    test_update_package_json_version()
    test_update_version_file_pyproject()
    test_nested_hooks_directory()
    print("All tests passed.")


def test_find_version_files_never_enters_an_excluded_directory(monkeypatch):
    """GIVEN a .venv full of manifests THEN the walk prunes it, not filters it.

    Eight rglob passes each walked every excluded tree before discarding
    what they found, which is most of the run time in a checkout with a venv.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "pyproject.toml").write_text('version = "1.0.0"\n')
        venv = root / ".venv" / "lib"
        venv.mkdir(parents=True)
        (venv / "pyproject.toml").write_text('version = "9.9.9"\n')
        plugin = root / "plugins" / "p" / ".claude-plugin"
        plugin.mkdir(parents=True)
        (plugin / "plugin.json").write_text('{"version": "1.0.0"}')

        visited: list[str] = []
        real_walk = os.walk

        def recording_walk(top, *args, **kwargs):
            for dirpath, dirnames, filenames in real_walk(top, *args, **kwargs):
                visited.append(dirpath)
                yield dirpath, dirnames, filenames

        monkeypatch.setattr(os, "walk", recording_walk)
        files = update_versions.find_version_files(root, include_cache=False)

        assert [f.relative_to(root).as_posix() for f in files] == [
            "plugins/p/.claude-plugin/plugin.json",
            "pyproject.toml",
        ]
        assert visited, "find_version_files must walk with os.walk"
        assert not any(".venv" in Path(d).parts for d in visited)


def test_the_openclaw_manifest_is_a_version_file(tmp_path: Path) -> None:
    """It is outside .claude-plugin, and stayed at 1.7.1 for many releases."""
    manifest = tmp_path / "bridge" / "openclaw" / "openclaw.plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"name": "x", "version": "1.7.1"}')
    assert manifest in update_versions.find_version_files(tmp_path)
    assert update_versions.update_version_file(manifest, "2.0.0", dry_run=False)
    assert '"version": "2.0.0"' in manifest.read_text()
