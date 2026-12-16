"""Tests for tool performance analysis functionality."""

import json
import subprocess
from pathlib import Path

import pytest

from abstract.skills_eval import ToolPerformanceAnalyzer
from abstract.skills_eval import performance as performance_module

# Test constants
EXPECTED_TOOL_COUNT = 3

# Scripted wall-clock cost and output of each fixture tool. slow-tool's 0.3s
# matches the sleep in its source; the others are faster.
SCRIPTED_RUNS = {
    "fast-tool.py": (0.01, "Tool executed successfully\n"),
    "slow-tool.py": (0.3, "Slow tool completed\n"),
    "memory-intensive-tool.py": (0.02, "Processed 100 items\n"),
}


@pytest.fixture
def scripted_runs(monkeypatch):
    """Replace the tool subprocess and the clock with a scripted pair.

    Each run advances a fake clock by the tool's scripted cost, so the
    analyzer's timing arithmetic sees the same spans on every run without
    spawning an interpreter per tool.
    """
    clock = [1000.0]

    def run(argv, **kwargs):
        cost, stdout = SCRIPTED_RUNS[Path(argv[0]).name]
        clock[0] += cost
        return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(performance_module.subprocess, "run", run)
    monkeypatch.setattr(performance_module.time, "perf_counter", lambda: clock[0])


class TestToolPerformanceAnalyzer:
    """Test cases for ToolPerformanceAnalyzer."""

    @pytest.fixture
    def sample_tools_dir(self, tmp_path):
        """Create a temporary directory with sample tools."""
        tools_data = {
            "fast-tool.py": """#!/usr/bin/env python3
import sys

def main():
    # Fast execution
    print("Tool executed successfully")

if __name__ == "__main__":
    main()
""",
            "slow-tool.py": """#!/usr/bin/env python3
import time
import sys

def main():
    # Simulate slow operation - use 0.3s to validate clear difference from fast tool
    # even with Python startup overhead variance
    time.sleep(0.3)
    print("Slow tool completed")

if __name__ == "__main__":
    main()
""",
            "memory-intensive-tool.py": """#!/usr/bin/env python3
import sys

def main():
    # Simulate memory-intensive operation
    large_data = ['x' * 1000 for _ in range(100)]
    print(f"Processed {len(large_data)} items")

if __name__ == "__main__":
    main()
""",
        }

        for tool_name, content in tools_data.items():
            tool_path = tmp_path / tool_name
            tool_path.write_text(content)
            tool_path.chmod(0o755)  # Make executable

        return tmp_path

    def test_analyzer_initialization(self, sample_tools_dir) -> None:
        """Test analyzer initializes correctly."""
        analyzer = ToolPerformanceAnalyzer(sample_tools_dir)
        assert analyzer.tools_dir == sample_tools_dir
        assert isinstance(analyzer.performance_metrics, dict)

    def test_discover_tools(self, sample_tools_dir) -> None:
        """Test tool discovery."""
        analyzer = ToolPerformanceAnalyzer(sample_tools_dir)
        tools = analyzer.discover_tools()

        assert len(tools) == EXPECTED_TOOL_COUNT
        tool_names = [tool["name"] for tool in tools]
        assert "fast-tool.py" in tool_names
        assert "slow-tool.py" in tool_names
        assert "memory-intensive-tool.py" in tool_names

    def test_measure_execution_time(self, sample_tools_dir) -> None:
        """Test execution time measurement."""
        analyzer = ToolPerformanceAnalyzer(sample_tools_dir)

        # Measure fast tool
        fast_metrics = analyzer.measure_tool_performance("fast-tool.py")
        assert "execution_time" in fast_metrics
        assert "memory_usage" in fast_metrics
        assert "cpu_usage" in fast_metrics
        # No absolute bound: interpreter start-up alone measured 1.0-1.6s on
        # a loaded laptop, so "fast" is only meaningful relative to a slow
        # tool, which the next test checks. A timeout also reports a time,
        # so what this pins is that the run finished.
        assert fast_metrics["success"] is True
        assert "timeout" not in fast_metrics

    def test_compare_tool_performance(self, sample_tools_dir, scripted_runs) -> None:
        """execution_time is the elapsed span the analyzer measured.

        A real comparison of a sleeping tool against a quick one is a
        wall-clock race: under the commit hook's load the quick tool once
        took 3.1s and the sleeping one 2.7s. The clock is faked instead,
        so the test pins the arithmetic and stays deterministic.
        """
        analyzer = ToolPerformanceAnalyzer(sample_tools_dir)

        fast_metrics = analyzer.measure_tool_performance("fast-tool.py")
        slow_metrics = analyzer.measure_tool_performance("slow-tool.py")

        assert fast_metrics["execution_time"] == pytest.approx(0.01)
        assert slow_metrics["execution_time"] == pytest.approx(0.3)
        assert slow_metrics["execution_time"] > fast_metrics["execution_time"]

    def test_benchmark_all_tools(self, sample_tools_dir, scripted_runs) -> None:
        """Test detailed benchmarking of all tools."""
        analyzer = ToolPerformanceAnalyzer(sample_tools_dir)
        benchmark_results = analyzer.benchmark_all_tools()

        assert "total_tools" in benchmark_results
        assert "tools" in benchmark_results
        assert "summary" in benchmark_results
        assert benchmark_results["total_tools"] == EXPECTED_TOOL_COUNT
        assert len(benchmark_results["tools"]) == EXPECTED_TOOL_COUNT

    def test_generate_performance_report(self, sample_tools_dir, scripted_runs) -> None:
        """Test performance report generation."""
        analyzer = ToolPerformanceAnalyzer(sample_tools_dir)
        benchmark_results = analyzer.benchmark_all_tools()
        report = analyzer.generate_report(benchmark_results)

        assert "Performance Analysis Report" in report
        assert "Total Tools" in report
        assert "fast-tool.py" in report
        assert "slow-tool.py" in report
        assert "Performance Summary" in report

    def test_handle_missing_tools(self, tmp_path) -> None:
        """Test handling of non-existent tools."""
        analyzer = ToolPerformanceAnalyzer(tmp_path)

        # Should handle missing tool gracefully
        with pytest.raises(FileNotFoundError, match="Tool not found"):
            analyzer.measure_tool_performance("non-existent-tool.py")

    def test_analyze_resource_usage(self, sample_tools_dir) -> None:
        """Test resource usage analysis."""
        analyzer = ToolPerformanceAnalyzer(sample_tools_dir)

        # Test memory-intensive tool
        memory_metrics = analyzer.measure_tool_performance("memory-intensive-tool.py")
        assert "memory_usage" in memory_metrics
        assert memory_metrics["memory_usage"] > 0

    def test_export_performance_data(
        self, sample_tools_dir, tmp_path, scripted_runs
    ) -> None:
        analyzer = ToolPerformanceAnalyzer(sample_tools_dir)
        benchmark_results = analyzer.benchmark_all_tools()

        export_file = tmp_path / "performance_data.json"
        analyzer.export_results(benchmark_results, export_file)

        assert export_file.exists()

        # Verify exported data
        with open(export_file) as f:
            exported_data = json.load(f)

        assert "total_tools" in exported_data
        assert "tools" in exported_data
        assert "summary" in exported_data
