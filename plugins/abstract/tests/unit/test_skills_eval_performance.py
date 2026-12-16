"""Tests for src/abstract/skills_eval/performance.py.

Feature: Tool performance analysis
    As a developer
    I want all branches of ToolPerformanceAnalyzer tested
    So that performance metrics are collected and reported correctly
"""

from __future__ import annotations

import json
import stat
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from abstract.skills_eval.performance import ToolPerformanceAnalyzer

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def skills_dir(tmp_path: Path) -> Path:
    """Given a skills directory with an executable tool."""
    tool = tmp_path / "my-tool"
    tool.write_text("#!/bin/sh\necho hello\n")
    tool.chmod(tool.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    return tmp_path


@pytest.fixture
def empty_dir(tmp_path: Path) -> Path:
    """Given an empty directory."""
    return tmp_path


@pytest.fixture
def analyzer(skills_dir: Path) -> ToolPerformanceAnalyzer:
    """Given an analyzer for a skills directory with one tool."""
    return ToolPerformanceAnalyzer(skills_dir)


@pytest.fixture
def empty_analyzer(empty_dir: Path) -> ToolPerformanceAnalyzer:
    """Given an analyzer for an empty directory."""
    return ToolPerformanceAnalyzer(empty_dir)


# ---------------------------------------------------------------------------
# Tests: __init__
# ---------------------------------------------------------------------------


class TestInit:
    """Feature: ToolPerformanceAnalyzer initializes correctly."""

    @pytest.mark.unit
    def test_skills_dir_set(self, tmp_path: Path) -> None:
        """Scenario: Constructor sets skills_dir and tools_dir."""
        analyzer = ToolPerformanceAnalyzer(tmp_path)
        assert analyzer.skills_dir == tmp_path
        assert analyzer.tools_dir == tmp_path

    @pytest.mark.unit
    def test_performance_metrics_empty_initially(self, tmp_path: Path) -> None:
        """Scenario: performance_metrics is empty dict initially."""
        analyzer = ToolPerformanceAnalyzer(tmp_path)
        assert analyzer.performance_metrics == {}


# ---------------------------------------------------------------------------
# Tests: discover_tools
# ---------------------------------------------------------------------------


class TestDiscoverTools:
    """Feature: discover_tools finds executable files in directory."""

    @pytest.mark.unit
    def test_empty_dir_returns_empty_list(
        self, empty_analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Empty directory returns empty tools list."""
        tools = empty_analyzer.discover_tools()
        assert tools == []

    @pytest.mark.unit
    def test_executable_file_discovered(
        self, analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Executable file is included in tools list."""
        tools = analyzer.discover_tools()
        names = [t["name"] for t in tools]
        assert "my-tool" in names

    @pytest.mark.unit
    def test_non_executable_file_excluded(self, tmp_path: Path) -> None:
        """Scenario: Non-executable file is not included."""
        non_exec = tmp_path / "not-executable.sh"
        non_exec.write_text("#!/bin/sh\necho hello\n")
        # Explicitly remove execute bit
        non_exec.chmod(0o644)
        analyzer = ToolPerformanceAnalyzer(tmp_path)
        tools = analyzer.discover_tools()
        names = [t["name"] for t in tools]
        assert "not-executable.sh" not in names

    @pytest.mark.unit
    def test_hidden_file_excluded(self, tmp_path: Path) -> None:
        """Scenario: Hidden files (starting with .) are excluded."""
        hidden = tmp_path / ".hidden-tool"
        hidden.write_text("#!/bin/sh\n")
        hidden.chmod(hidden.stat().st_mode | stat.S_IEXEC)
        analyzer = ToolPerformanceAnalyzer(tmp_path)
        tools = analyzer.discover_tools()
        names = [t["name"] for t in tools]
        assert ".hidden-tool" not in names

    @pytest.mark.unit
    def test_test_files_excluded(self, tmp_path: Path) -> None:
        """Scenario: Files with 'test' in the name are excluded."""
        test_file = tmp_path / "test_something"
        test_file.write_text("#!/bin/sh\n")
        test_file.chmod(test_file.stat().st_mode | stat.S_IEXEC)
        analyzer = ToolPerformanceAnalyzer(tmp_path)
        tools = analyzer.discover_tools()
        names = [t["name"] for t in tools]
        assert "test_something" not in names

    @pytest.mark.unit
    def test_tool_dict_has_name_and_path(
        self, analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Each tool dict contains 'name' and 'path' keys."""
        tools = analyzer.discover_tools()
        for tool in tools:
            assert "name" in tool
            assert "path" in tool


# ---------------------------------------------------------------------------
# Tests: measure_tool_performance
# ---------------------------------------------------------------------------


class TestMeasureToolPerformance:
    """Feature: measure_tool_performance collects tool metrics."""

    @pytest.mark.unit
    def test_missing_tool_raises_file_not_found(
        self, empty_analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Non-existent tool raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            empty_analyzer.measure_tool_performance("nonexistent")

    @pytest.mark.unit
    def test_successful_tool_returns_metrics(
        self, analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Existing tool returns dict with performance metrics."""
        result = analyzer.measure_tool_performance("my-tool")
        assert "name" in result
        assert "execution_time" in result
        assert "exit_code" in result
        assert "success" in result
        assert "memory_usage" in result
        assert "cpu_usage" in result

    @pytest.mark.unit
    def test_timeout_returns_timeout_metrics(
        self, analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Tool that times out returns timeout metrics."""
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("cmd", 5)):
            result = analyzer.measure_tool_performance("my-tool")
        assert result["timeout"] is True
        assert result["execution_time"] == 5.0
        assert result["success"] is False

    @pytest.mark.unit
    def test_failed_tool_sets_success_false(self, tmp_path: Path) -> None:
        """Scenario: Tool with non-zero exit code has success=False."""
        tool = tmp_path / "fail-tool"
        tool.write_text("#!/bin/sh\nexit 1\n")
        tool.chmod(tool.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
        analyzer = ToolPerformanceAnalyzer(tmp_path)
        result = analyzer.measure_tool_performance("fail-tool")
        assert result["success"] is False
        assert result["exit_code"] == 1

    @pytest.mark.unit
    def test_output_length_reflects_output(self, tmp_path: Path) -> None:
        """Scenario: output_length reflects combined stdout+stderr length."""
        tool = tmp_path / "chatty-tool"
        tool.write_text("#!/bin/sh\necho 'hello world'\n")
        tool.chmod(tool.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
        analyzer = ToolPerformanceAnalyzer(tmp_path)
        result = analyzer.measure_tool_performance("chatty-tool")
        assert result["output_length"] > 0


# ---------------------------------------------------------------------------
# Tests: benchmark_all_tools
# ---------------------------------------------------------------------------


class TestBenchmarkAllTools:
    """Feature: benchmark_all_tools runs benchmarks on all tools."""

    @pytest.mark.unit
    def test_empty_dir_returns_zero_total(
        self, empty_analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Empty directory returns zero total_tools."""
        result = empty_analyzer.benchmark_all_tools()
        assert result["total_tools"] == 0
        assert result["tools"] == []

    @pytest.mark.unit
    def test_with_tool_returns_summary(self, analyzer: ToolPerformanceAnalyzer) -> None:
        """Scenario: Directory with tool returns summary with statistics."""
        result = analyzer.benchmark_all_tools()
        assert "summary" in result
        assert "average_execution_time" in result["summary"]
        assert "successful_tools" in result["summary"]
        assert "failed_tools" in result["summary"]

    @pytest.mark.unit
    def test_summary_counts_correct(self, analyzer: ToolPerformanceAnalyzer) -> None:
        """Scenario: successful + failed = total_tools."""
        result = analyzer.benchmark_all_tools()
        summary = result["summary"]
        total = summary["successful_tools"] + summary["failed_tools"]
        assert total == result["total_tools"]

    @pytest.mark.unit
    def test_tool_error_added_to_results(
        self, analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Tool that raises FileNotFoundError is added as error result."""
        with patch.object(
            analyzer,
            "measure_tool_performance",
            side_effect=FileNotFoundError("gone"),
        ):
            result = analyzer.benchmark_all_tools()
        assert result["total_tools"] > 0
        assert all(not t.get("success") for t in result["tools"])


# ---------------------------------------------------------------------------
# Tests: generate_report
# ---------------------------------------------------------------------------


class TestGenerateReport:
    """Feature: generate_report produces a formatted markdown report."""

    @pytest.mark.unit
    def test_report_contains_header(
        self, empty_analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Report starts with Performance Analysis Report header."""
        results = {"total_tools": 0, "tools": [], "summary": {}}
        report = empty_analyzer.generate_report(results)
        assert "# Performance Analysis Report" in report

    @pytest.mark.unit
    def test_report_contains_tool_count(
        self, empty_analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Report includes total tools count."""
        results = {"total_tools": 3, "tools": [], "summary": {}}
        report = empty_analyzer.generate_report(results)
        assert "3" in report

    @pytest.mark.unit
    def test_report_lists_tools(self, empty_analyzer: ToolPerformanceAnalyzer) -> None:
        """Scenario: Report includes tool names in Tool Details section."""
        results = {
            "total_tools": 1,
            "tools": [{"name": "my-tool", "execution_time": 0.1, "success": True}],
            "summary": {"average_execution_time": 0.1, "successful_tools": 1},
        }
        report = empty_analyzer.generate_report(results)
        assert "my-tool" in report
        assert "Tool Details" in report

    @pytest.mark.unit
    def test_report_shows_pass_status(
        self, empty_analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Successful tool shows PASS status in report."""
        results = {
            "total_tools": 1,
            "tools": [{"name": "t", "execution_time": 0.1, "success": True}],
            "summary": {},
        }
        report = empty_analyzer.generate_report(results)
        assert "PASS" in report

    @pytest.mark.unit
    def test_report_shows_fail_status(
        self, empty_analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Failed tool shows FAIL status in report."""
        results = {
            "total_tools": 1,
            "tools": [{"name": "t", "execution_time": 0.1, "success": False}],
            "summary": {},
        }
        report = empty_analyzer.generate_report(results)
        assert "FAIL" in report

    @pytest.mark.unit
    def test_report_includes_average_time(
        self, empty_analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: Report includes average execution time when summary present."""
        results = {
            "total_tools": 1,
            "tools": [],
            "summary": {"average_execution_time": 0.123, "successful_tools": 1},
        }
        report = empty_analyzer.generate_report(results)
        assert "0.123" in report


# ---------------------------------------------------------------------------
# Tests: export_results
# ---------------------------------------------------------------------------


class TestExportResults:
    """Feature: export_results writes benchmark data to JSON file."""

    @pytest.mark.unit
    def test_creates_valid_json_file(
        self, empty_analyzer: ToolPerformanceAnalyzer, tmp_path: Path
    ) -> None:
        """Scenario: export_results writes valid JSON."""
        results = {"total_tools": 1, "tools": [], "summary": {}}
        export_path = tmp_path / "results.json"
        empty_analyzer.export_results(results, export_path)
        assert export_path.exists()
        data = json.loads(export_path.read_text())
        assert "total_tools" in data

    @pytest.mark.unit
    def test_exported_data_matches_input(
        self, empty_analyzer: ToolPerformanceAnalyzer, tmp_path: Path
    ) -> None:
        """Scenario: Exported JSON data matches the input benchmark results."""
        results = {
            "total_tools": 2,
            "tools": [{"name": "a"}, {"name": "b"}],
            "summary": {"average_execution_time": 0.5},
        }
        export_path = tmp_path / "bench.json"
        empty_analyzer.export_results(results, export_path)
        data = json.loads(export_path.read_text())
        assert data["total_tools"] == 2


# ---------------------------------------------------------------------------
# Tests: analyze_tools and get_performance_report
# ---------------------------------------------------------------------------


class TestAnalyzeToolsAndReport:
    """Feature: analyze_tools and get_performance_report delegate correctly."""

    @pytest.mark.unit
    def test_analyze_tools_delegates_to_benchmark(
        self, empty_analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: analyze_tools returns same structure as benchmark_all_tools."""
        result = empty_analyzer.analyze_tools()
        assert "total_tools" in result
        assert "tools" in result
        assert "summary" in result

    @pytest.mark.unit
    def test_get_performance_report_returns_string(
        self, empty_analyzer: ToolPerformanceAnalyzer
    ) -> None:
        """Scenario: get_performance_report returns a markdown string."""
        report = empty_analyzer.get_performance_report()
        assert isinstance(report, str)
        assert "Performance" in report


class TestToolsWithTheSameName:
    """Two skills may each ship a run.sh; each is a separate tool."""

    def test_benchmark_measures_each_discovered_file(self, tmp_path: Path) -> None:
        """Looking a tool up by name ran the first run.sh found, twice."""
        for skill, code in (("a", 0), ("b", 3)):
            script = tmp_path / skill / "run.sh"
            script.parent.mkdir()
            script.write_text(f"#!/bin/sh\nexit {code}\n")
            script.chmod(0o755)

        report = ToolPerformanceAnalyzer(tmp_path).benchmark_all_tools()

        by_path = {Path(t["path"]).parent.name: t["exit_code"] for t in report["tools"]}
        assert by_path == {"a": 0, "b": 3}


class TestMonotonicTiming:
    """Feature: execution time survives wall-clock adjustments."""

    @pytest.mark.unit
    def test_execution_time_ignores_wall_clock_step_back(
        self, skills_dir: Path
    ) -> None:
        """Scenario: the system clock steps back mid-run.

        Given the wall clock jumps backwards while a tool runs
        When its performance is measured
        Then the execution time is still non-negative
        """
        analyzer = ToolPerformanceAnalyzer(skills_dir)
        with patch("time.time", side_effect=[1000.0, 997.0]):
            metrics = analyzer.measure_tool_performance("my-tool")
        assert metrics["execution_time"] >= 0
