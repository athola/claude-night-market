"""Unit tests for CLI module.

Tests the command-line interface entry point.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from parseltongue.cli import main


class TestCLI:
    """Tests for CLI entry point."""

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_main_with_no_args(self, capsys) -> None:
        """Given no arguments, CLI should print usage and return 0."""
        result = main([])

        assert result == 0

        captured = capsys.readouterr()
        assert "Parseltongue" in captured.out
        assert "Usage" in captured.out

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_main_with_nonexistent_path(self, capsys) -> None:
        """Given a nonexistent path, CLI should return 1."""
        result = main(["check-compat", "/nonexistent/path.py"])

        assert result == 1

        captured = capsys.readouterr()
        assert "does not exist" in captured.err

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_main_analyze_async(self, capsys) -> None:
        """Given a valid file, analyze-async returns results."""
        with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
            f.write("async def hello(): await something()\n")
            f.flush()
            result = main(["analyze-async", f.name])

        assert result == 0
        captured = capsys.readouterr()
        assert "async_functions" in captured.out

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_analyze_async_reports_blocking_calls_and_missing_awaits(
        self, capsys, tmp_path
    ) -> None:
        """Given an async function that sleeps and drops an await.

        WHEN analyze-async runs on it
        THEN the blocking call and the missing await are both reported,
        which is what /parseltongue:check-async promises its reader.
        """
        source = tmp_path / "sample.py"
        source.write_text(
            "import time\n"
            "async def fetch():\n"
            "    return 1\n"
            "async def main():\n"
            "    time.sleep(1)\n"
            "    fetch()\n"
        )

        assert main(["analyze-async", str(source)]) == 0
        report = json.loads(capsys.readouterr().out)

        assert "time_sleep" in report["blocking_patterns"]
        assert report["missing_awaits"]["main"]["line_number"] == 6
        for section in (
            "error_handling",
            "timeout_analysis",
            "resource_management",
            "concurrency_patterns",
            "race_conditions",
        ):
            assert section in report

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_main_check_compat(self, capsys) -> None:
        """Given a valid file, check-compat returns results."""
        with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
            f.write("x: int = 5\n")
            f.flush()
            result = main(["check-compat", f.name])

        assert result == 0
        captured = capsys.readouterr()
        assert "minimum_version" in captured.out

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_main_detect_patterns(self, capsys) -> None:
        """Given a valid file, detect-patterns returns results."""
        with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
            f.write("class Foo:\n    pass\n")
            f.flush()
            result = main(["detect-patterns", f.name])

        assert result == 0
        captured = capsys.readouterr()
        assert "patterns" in captured.out

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_main_test_guide(self, capsys) -> None:
        """Given a valid file, test-guide returns results."""
        with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
            f.write("def hello(): pass\n")
            f.flush()
            result = main(["test-guide", f.name])

        assert result == 0
        captured = capsys.readouterr()
        assert "recommendations" in captured.out

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_main_transform(self, capsys) -> None:
        """Given a valid file, transform returns results."""
        with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
            f.write("x = dict()\n")
            f.flush()
            result = main(["transform", f.name])

        assert result == 0
        captured = capsys.readouterr()
        assert "transformed_code" in captured.out

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_main_directory_input(self, capsys) -> None:
        """Given a directory, CLI reads all .py files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "sample.py"
            p.write_text("async def foo(): await bar()\n")
            result = main(["analyze-async", tmpdir])

        assert result == 0
        captured = capsys.readouterr()
        assert "async_functions" in captured.out

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_directory_reports_each_file_and_fails_on_any_error(
        self, tmp_path: Path, capsys
    ) -> None:
        """Given a directory holding one good and one unparseable file,
        the report keys each file by relative path, flags the run as an
        error, skips empty files, and exits 1.
        """
        (tmp_path / "good.py").write_text("async def foo(): await bar()\n")
        (tmp_path / "pkg").mkdir()
        (tmp_path / "pkg" / "bad.py").write_text("def broken(:\n")
        (tmp_path / "empty.py").write_text("")

        result = main(["analyze-async", str(tmp_path)])

        assert result == 1
        report = json.loads(capsys.readouterr().out)
        assert sorted(report["files"]) == ["good.py", "pkg/bad.py"]
        assert "error" in report["files"]["pkg/bad.py"]
        assert "error" not in report["files"]["good.py"]
        assert report["error"] == "one or more files failed to analyze"

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_main_empty_directory(self, capsys) -> None:
        """Given an empty directory, CLI returns 1."""
        with tempfile.TemporaryDirectory() as tmpdir:
            result = main(["analyze-async", tmpdir])

        assert result == 1

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_main_with_none_uses_sys_argv(self, monkeypatch, capsys) -> None:
        """Given None for argv, CLI should use sys.argv[1:]."""
        monkeypatch.setattr("sys.argv", ["parseltongue"])

        result = main(None)

        assert result == 0

        captured = capsys.readouterr()
        assert "Parseltongue" in captured.out
