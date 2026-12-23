"""Tests for test_analyzer.py script."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).parent.parent / "scripts" / "test_analyzer.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("sanctum_test_analyzer", SCRIPT_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["sanctum_test_analyzer"] = module
    spec.loader.exec_module(module)
    return module


def _build_codebase(root: Path) -> None:
    """Create a small codebase with mixed test coverage."""
    src_dir = root / "src"
    src_dir.mkdir()
    (src_dir / "covered.py").write_text(
        "def hello():\n    return 1\n\nclass Greeter:\n    def hi(self):\n        pass\n"
    )
    (src_dir / "uncovered.py").write_text(
        "def lonely():\n    return 0\n\nclass Solo:\n    pass\n"
    )
    (src_dir / "__init__.py").write_text("")

    test_dir = root / "tests"
    test_dir.mkdir()
    (test_dir / "test_covered.py").write_text(
        "def test_hello():\n    pass\n\ndef test_greeter():\n    pass\n"
    )


def test_test_analyzer_class_initializes():
    module = _load_script()
    analyzer = module.TestAnalyzer(Path("/tmp"))  # noqa: S108 - test fixture path, not user input
    assert analyzer.codebase_path == Path("/tmp")  # noqa: S108 - test fixture path, not user input
    assert "test_*.py" in analyzer.test_patterns
    assert "*.py" in analyzer.source_patterns


def test_scan_for_test_gaps_finds_uncovered_files(tmp_path):
    module = _load_script()
    _build_codebase(tmp_path)
    analyzer = module.TestAnalyzer(tmp_path)
    results = analyzer.scan_for_test_gaps()

    assert "source_files" in results
    assert "test_files" in results
    assert "uncovered_files" in results
    assert "coverage_gaps" in results
    # uncovered.py has no test_uncovered.py
    assert tmp_path / "src" / "uncovered.py" in results["uncovered_files"]
    assert tmp_path / "src" / "covered.py" not in results["uncovered_files"]


def test_scan_for_test_gaps_excludes_init_and_test_files(tmp_path):
    module = _load_script()
    _build_codebase(tmp_path)
    analyzer = module.TestAnalyzer(tmp_path)
    results = analyzer.scan_for_test_gaps()
    source_names = {f.name for f in results["source_files"]}
    assert "__init__.py" not in source_names
    assert all(not n.startswith("test_") for n in source_names)


def test_find_test_file_in_tests_dir(tmp_path):
    module = _load_script()
    _build_codebase(tmp_path)
    analyzer = module.TestAnalyzer(tmp_path)
    src = tmp_path / "src" / "covered.py"
    test_files = list((tmp_path / "tests").glob("test_*.py"))
    found = analyzer._find_test_file(src, test_files)
    assert found is not None
    assert found.name == "test_covered.py"


def test_find_test_file_returns_none_for_missing(tmp_path):
    module = _load_script()
    _build_codebase(tmp_path)
    analyzer = module.TestAnalyzer(tmp_path)
    src = tmp_path / "src" / "uncovered.py"
    test_files = list((tmp_path / "tests").glob("test_*.py"))
    assert analyzer._find_test_file(src, test_files) is None


def test_analyze_file_coverage_no_test_file(tmp_path):
    module = _load_script()
    src = tmp_path / "lonely.py"
    src.write_text("def lone(): pass\n")
    analyzer = module.TestAnalyzer(tmp_path)
    out = analyzer._analyze_file_coverage(src, [])
    assert out is not None
    assert out["test_file"] is None
    assert out["coverage_percentage"] == 0
    assert "lone" in out["missing_tests"]


def test_analyze_file_coverage_with_matching_test(tmp_path):
    module = _load_script()
    _build_codebase(tmp_path)
    src = tmp_path / "src" / "covered.py"
    tests = list((tmp_path / "tests").glob("test_*.py"))
    analyzer = module.TestAnalyzer(tmp_path)
    out = analyzer._analyze_file_coverage(src, tests)
    assert out is not None
    assert out["test_file"] is not None
    # Both `hello` and `Greeter` are tested by name match
    assert out["coverage_percentage"] > 0


def test_analyze_git_changes_outside_repo_returns_error(tmp_path):
    module = _load_script()
    analyzer = module.TestAnalyzer(tmp_path)
    out = analyzer.analyze_git_changes()
    assert "error" in out


def test_analyze_git_changes_in_real_repo(tmp_path):
    module = _load_script()
    # Initialize a tiny git repo with two commits so HEAD~1 exists
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.email", "t@example.com"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.name", "Tester"],
        check=True,
    )
    (tmp_path / "first.py").write_text("x = 1\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-q", "-m", "first"],
        check=True,
    )
    (tmp_path / "second.py").write_text("y = 2\n")
    (tmp_path / "first.py").write_text("x = 99\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-q", "-m", "second"],
        check=True,
    )

    analyzer = module.TestAnalyzer(tmp_path)
    out = analyzer.analyze_git_changes()
    assert "error" not in out
    cats = out["categories"]
    assert any("second.py" in p for p in cats["added"])
    assert any("first.py" in p for p in cats["modified"])


def test_generate_report_invalid_type():
    module = _load_script()
    a = module.TestAnalyzer(Path("/tmp"))  # noqa: S108 - test fixture path, not user input
    out = a.generate_report("nonsense")
    assert "Invalid" in out


def test_generate_report_changes_outside_repo_returns_error_json(tmp_path):
    module = _load_script()
    a = module.TestAnalyzer(tmp_path)
    out = a.generate_report("changes")
    parsed = json.loads(out)
    assert "error" in parsed


def test_make_serializable_handles_paths_dicts_lists():
    module = _load_script()
    obj = {
        "p": Path("/tmp/x"),  # noqa: S108 - test fixture path, not user input
        "items": [Path("/a"), {"nested": Path("/b")}],
        "raw": 42,
    }
    out = module._make_serializable(obj)
    assert out["p"] == "/tmp/x"  # noqa: S108 - test fixture path, not user input
    assert out["items"][0] == "/a"
    assert out["items"][1]["nested"] == "/b"
    assert out["raw"] == 42


def test_main_help_runs(monkeypatch, capsys):
    module = _load_script()
    monkeypatch.setattr(sys, "argv", ["test_analyzer.py"])
    # No args -> prints help and returns
    module.main()
    out = capsys.readouterr().out
    assert "Analyze" in out or "scan" in out.lower()


def test_main_scan_human_output(tmp_path, monkeypatch, capsys):
    module = _load_script()
    _build_codebase(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        ["test_analyzer.py", "--scan", str(tmp_path)],
    )
    module.main()
    out = capsys.readouterr().out
    assert "Test Analysis Report" in out
    assert "Uncovered" in out


def test_main_scan_json_output(tmp_path, monkeypatch, capsys):
    module = _load_script()
    _build_codebase(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        ["test_analyzer.py", "--scan", str(tmp_path), "--output-json"],
    )
    module.main()
    out = capsys.readouterr().out
    parsed = json.loads(out)
    assert parsed["success"] is True
    assert "uncovered_files" in parsed["data"]


def test_main_changes_in_real_repo(tmp_path, monkeypatch, capsys):
    module = _load_script()
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.email", "t@example.com"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.name", "Tester"],
        check=True,
    )
    (tmp_path / "a.py").write_text("x=1\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-q", "-m", "a"], check=True)
    (tmp_path / "b.py").write_text("y=2\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-q", "-m", "b"], check=True)
    monkeypatch.setattr(
        sys,
        "argv",
        ["test_analyzer.py", "--changes", str(tmp_path), "--output-json"],
    )
    module.main()
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["success"] is True


def test_main_error_path_prints_failure(monkeypatch, capsys):
    """Main raises SystemExit when TestAnalyzer fails internally."""
    module = _load_script()

    # Force an exception by passing a path that won't resolve
    class _Boom:
        def __init__(self, *args, **kwargs):
            del args, kwargs
            raise RuntimeError("boom")

    monkeypatch.setattr(module, "TestAnalyzer", _Boom)
    monkeypatch.setattr(
        sys,
        "argv",
        ["test_analyzer.py", "--scan", "/tmp"],  # noqa: S108 - test fixture path, not user input
    )
    raised = False
    try:
        module.main()
    except SystemExit:
        raised = True
    assert raised
    assert "boom" in (capsys.readouterr().out + capsys.readouterr().err)


def test_analyze_git_changes_reports_the_new_path_for_a_rename(tmp_path):
    """A rename line carries two tabs, and only the new path exists after it.

    ``git diff --name-status`` writes a rename as ``R100\told.py\tnew.py``.
    ``line.split("\t", 1)`` left ``file_name`` as ``"old.py\tnew.py"``,
    which still ends in ``.py``, so the extension filter passed it through
    and every consumer downstream received one path containing a tab.
    Reproduced against real git before this test was written.
    """
    module = _load_script()

    def fake_run(cmd, **kwargs):
        class _Result:
            returncode = 0
            stdout = "R100\told_module.py\tnew_module.py\nM\tkept.py\n"
            stderr = ""

        return _Result()

    analyzer = module.TestAnalyzer(tmp_path)
    original = module.subprocess.run
    module.subprocess.run = fake_run
    try:
        out = analyzer.analyze_git_changes()
    finally:
        module.subprocess.run = original

    reported = {str(p) for p in out["changed_files"]}
    assert "new_module.py" in reported
    assert not any("\t" in name for name in reported), (
        f"a path still carries an embedded tab: {sorted(reported)}"
    )


def test_scan_skips_virtualenv_and_cache_directories(tmp_path):
    """A plugin root holds its .venv; vendored packages are not our source.

    GIVEN a codebase with src/, tests/, a .venv/ full of third-party
        modules, a .uv-cache/ and a node_modules/
    WHEN the analyzer scans for test gaps
    THEN only the files under src/ are reported as source
    AND nothing vendored appears as an uncovered file
    """
    module = _load_script()
    _build_codebase(tmp_path)
    for vendored in (
        tmp_path / ".venv" / "lib" / "site-packages" / "requests" / "api.py",
        tmp_path / ".uv-cache" / "archive" / "numpy" / "core.py",
        tmp_path / "node_modules" / "pkg" / "index.py",
        tmp_path / "src" / "__pycache__" / "stale.py",
    ):
        vendored.parent.mkdir(parents=True, exist_ok=True)
        vendored.write_text("def vendored():\n    return 1\n")

    results = module.TestAnalyzer(tmp_path).scan_for_test_gaps()

    reported = {f.name for f in results["source_files"]}
    assert "api.py" not in reported
    assert "core.py" not in reported
    assert "index.py" not in reported
    assert "stale.py" not in reported
    assert "test_api" not in results["uncovered_files"]
    assert "test_core" not in results["uncovered_files"]


def test_scan_ignores_conftest_and_fixture_modules(tmp_path):
    """Fixtures under tests/ and conftest.py are scaffolding, not source.

    GIVEN a codebase whose tests/fixtures/ holds sample modules and whose
        src/ carries a conftest.py
    WHEN the analyzer scans for test gaps
    THEN neither the fixture modules nor conftest.py are reported as
        uncovered source
    """
    module = _load_script()
    _build_codebase(tmp_path)
    fixture = tmp_path / "tests" / "fixtures" / "duplication" / "a.py"
    fixture.parent.mkdir(parents=True, exist_ok=True)
    fixture.write_text("X = 1\n")
    (tmp_path / "src" / "conftest.py").write_text("import pytest\n")

    results = module.TestAnalyzer(tmp_path).scan_for_test_gaps()

    reported = {f.name for f in results["source_files"]}
    assert "a.py" not in reported
    assert "conftest.py" not in reported
    assert "test_a" not in results["uncovered_files"]
    assert "test_conftest" not in results["uncovered_files"]


def test_codebase_under_a_directory_named_tests_still_has_source_files(
    tmp_path: Path,
) -> None:
    """Only segments below the codebase root decide what is a test."""
    module = _load_script()
    root = tmp_path / "tests" / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_text("def run():\n    return 1\n")

    results = module.TestAnalyzer(root).scan_for_test_gaps()

    assert [f.name for f in results["source_files"]] == ["app.py"]


def test_source_file_whose_name_contains_test_is_counted_as_source(
    tmp_path: Path,
) -> None:
    """latest_config.py is source; only test_*.py and *_test.py are tests."""
    module = _load_script()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "latest_config.py").write_text("VALUE = 1\n")

    results = module.TestAnalyzer(tmp_path).scan_for_test_gaps()

    assert [f.name for f in results["source_files"]] == ["latest_config.py"]


def test_analyze_git_changes_reads_a_non_ascii_path(tmp_path: Path) -> None:
    """Git C-quoted the name, so `"café.py"` failed the .py filter (SAN-3)."""
    module = _load_script()

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    git("init", "-q")
    (tmp_path / "seed.py").write_text("x = 1\n")
    git("add", "-A")
    git("commit", "-qm", "seed")
    (tmp_path / "café.py").write_text("y = 1\n")
    git("add", "-A")
    git("commit", "-qm", "cafe")

    report = module.TestAnalyzer(tmp_path).analyze_git_changes()

    assert any(path.endswith("café.py") for path in report["changed_files"])


def test_scanning_src_finds_tests_beside_it(tmp_path):
    """
    GIVEN a project with src/ and tests/ side by side
    WHEN only src/ is scanned, as the skill's own command does
    THEN the tests in tests/ still count, so covered.py is not uncovered
    """
    module = _load_script()
    _build_codebase(tmp_path)
    (tmp_path / "pyproject.toml").write_text("")
    results = module.TestAnalyzer(tmp_path / "src").scan_for_test_gaps()
    assert [p.name for p in results["uncovered_files"]] == ["uncovered.py"]
    assert tmp_path / "tests" / "test_covered.py" in results["test_files"]


def test_nested_test_directories_are_matched(tmp_path):
    """
    GIVEN a test at tests/unit/hooks/test_mod.py
    WHEN src/mod.py is analyzed
    THEN that file is its test file
    """
    module = _load_script()
    (tmp_path / "pyproject.toml").write_text("")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "mod.py").write_text("def run():\n    return 1\n")
    nested = tmp_path / "tests" / "unit" / "hooks"
    nested.mkdir(parents=True)
    (nested / "test_mod.py").write_text("def test_run():\n    assert True\n")
    results = module.TestAnalyzer(tmp_path).scan_for_test_gaps()
    assert results["uncovered_files"] == []
    assert results["coverage_gaps"] == []


def test_a_tool_named_test_star_is_source_not_test(tmp_path):
    """
    GIVEN scripts/test_helper.py, a tool with no test functions
    WHEN the project is scanned
    THEN it is a source file, not a test file
    """
    module = _load_script()
    (tmp_path / "scripts").mkdir()
    tool = tmp_path / "scripts" / "test_helper.py"
    tool.write_text("def main():\n    return 0\n")
    results = module.TestAnalyzer(tmp_path).scan_for_test_gaps()
    assert tool in results["source_files"]
    assert tool not in results["test_files"]


def test_human_report_prints_each_gap_reason(tmp_path, monkeypatch, capsys):
    module = _load_script()
    _build_codebase(tmp_path)
    monkeypatch.setattr(sys, "argv", ["test_analyzer.py", "--scan", str(tmp_path)])
    module.main()
    out = capsys.readouterr().out
    assert "no test file found" in out
    assert "no details" not in out


def test_analyze_git_changes_reports_a_missing_directory_as_an_error(tmp_path):
    """Running git in a directory that is gone is an environment failure."""
    module = _load_script()
    analyzer = module.TestAnalyzer(tmp_path / "gone")
    assert "error" in analyzer.analyze_git_changes()


def test_analyze_git_changes_lets_a_parsing_bug_propagate(tmp_path, monkeypatch):
    """A defect in the parsing loop raises instead of posing as an error.

    The handler caught Exception, so a bug in the loop came back as an
    ordinary {"error": ...} payload indistinguishable from "not a repo".
    """
    module = _load_script()

    class _Result:
        returncode = 0
        stdout = None  # forces AttributeError in the parser

    monkeypatch.setattr(module.subprocess, "run", lambda *a, **k: _Result())
    with pytest.raises(AttributeError):
        module.TestAnalyzer(tmp_path).analyze_git_changes()


@pytest.mark.parametrize(
    ("content", "error"),
    [
        (b"def broken(:\n", "invalid syntax"),
        (b"def f():\n    return '\xff'\n", "'utf-8' codec can't decode"),
    ],
    ids=["syntax", "encoding"],
)
@pytest.mark.parametrize("has_test", [False, True])
def test_a_source_file_that_does_not_parse_is_still_a_gap(
    tmp_path, content, error, has_test
):
    """
    GIVEN a source file Python cannot parse, with and without a test file
    WHEN the codebase is scanned
    THEN it is a coverage gap whose reason names the error
    AND it is uncovered only when no test file matches it
    """
    module = _load_script()
    _build_codebase(tmp_path)
    broken = tmp_path / "src" / "broken.py"
    broken.write_bytes(content)
    test_file = tmp_path / "tests" / "test_broken.py"
    if has_test:
        test_file.write_text("def test_broken():\n    assert True\n")

    results = module.TestAnalyzer(tmp_path).scan_for_test_gaps()

    (gap,) = [g for g in results["coverage_gaps"] if g["file"] == str(broken)]
    assert gap["reason"].startswith("source not analyzed: ")
    assert error in gap["reason"]
    assert gap["test_file"] == (str(test_file) if has_test else None)
    assert (broken in results["uncovered_files"]) is not has_test
