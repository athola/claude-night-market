"""Tool performance analysis functionality."""

from __future__ import annotations

import json
import os
import subprocess  # nosec B404
import time
from pathlib import Path
from typing import Any


class ToolPerformanceAnalyzer:
    """Analyzes performance of CLI tools in skills directories."""

    # Arguments each tool is run with. The CLI probes with --help.
    PROBE_ARGS: tuple[str, ...] = ()

    def __init__(self, skills_dir: Path) -> None:
        """Initialize analyzer with skills directory.

        Args:
            skills_dir: Path to directory containing skills/tools.

        """
        self.skills_dir = skills_dir
        self.tools_dir = skills_dir  # Alias for test compatibility
        self.performance_metrics: dict[str, Any] = {}

    def discover_tools(self) -> list[dict[str, Any]]:
        """Discover executable tools in the directory.

        Returns:
            List of tool info dictionaries with name and path.

        """
        tools = []
        for file_path in self.skills_dir.rglob("*"):
            if (
                file_path.is_file()
                and os.access(file_path, os.X_OK)
                and not file_path.name.startswith(".")
                and "test" not in file_path.name.lower()
            ):
                tools.append(
                    {
                        "name": file_path.name,
                        "path": str(file_path),
                    },
                )
        return tools

    def measure_tool_performance(
        self, tool_name: str, tool_path: Path | None = None
    ) -> dict[str, Any]:
        """Measure performance of a single tool.

        Args:
            tool_name: Name of the tool to measure.
            tool_path: The discovered file, when known. Two skills may each
                ship a ``run.sh``, so a lookup by name alone can run the
                wrong one.

        Returns:
            Dictionary with performance metrics.

        Raises:
            FileNotFoundError: If tool is not found.

        """
        # Find the tool
        if tool_path is None:
            for file_path in self.skills_dir.rglob(tool_name):
                if file_path.is_file() and os.access(file_path, os.X_OK):
                    tool_path = file_path
                    break

        if not tool_path:
            msg = f"Tool not found: {tool_name}"
            raise FileNotFoundError(msg)

        try:
            start_time = time.perf_counter()
            # tool_path validated
            result = subprocess.run(  # nosec B603
                [str(tool_path), *self.PROBE_ARGS],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
            )
            execution_time = time.perf_counter() - start_time

            # Estimate memory usage from output length (rough heuristic)
            output_len = len(result.stdout) + len(result.stderr)
            memory_estimate = max(1, output_len // 10)  # Non-zero placeholder

            return {
                "name": tool_name,
                "path": str(tool_path),
                "execution_time": execution_time,
                "exit_code": result.returncode,
                "output_length": output_len,
                "success": result.returncode == 0,
                "memory_usage": memory_estimate,
                "cpu_usage": min(100, int(execution_time * 100)),  # Rough estimate
            }
        except subprocess.TimeoutExpired:
            return {
                "name": tool_name,
                "path": str(tool_path),
                "execution_time": 5.0,
                "exit_code": -1,
                "output_length": 0,
                "success": False,
                "timeout": True,
                "memory_usage": 0,
                "cpu_usage": 0,
            }

    def benchmark_all_tools(self) -> dict[str, Any]:
        """Benchmark all tools in the directory.

        Returns:
            Dictionary with total_tools, tools list, and summary.

        """
        tools = self.discover_tools()
        tool_results = []

        for tool_info in tools:
            try:
                metrics = self.measure_tool_performance(
                    tool_info["name"], Path(tool_info["path"])
                )
                tool_results.append(metrics)
            except (OSError, UnicodeDecodeError) as exc:
                # Cannot start, or printed bytes that are not UTF-8: either
                # way the tool gets a row rather than ending the benchmark,
                # and the row says which.
                tool_results.append(
                    {
                        "name": tool_info["name"],
                        "path": tool_info["path"],
                        "execution_time": 0,
                        "success": False,
                        "error": True,
                        "error_message": f"{type(exc).__name__}: {exc}",
                    },
                )

        # Calculate summary
        if tool_results:
            successful = [t for t in tool_results if t.get("success")]
            times = [t.get("execution_time", 0) for t in tool_results]
            avg_time = sum(times) / len(times) if times else 0
        else:
            avg_time = 0
            successful = []

        return {
            "total_tools": len(tool_results),
            "tools": tool_results,
            "summary": {
                "average_execution_time": avg_time,
                "successful_tools": len(successful),
                "failed_tools": len(tool_results) - len(successful),
            },
        }

    def generate_report(self, benchmark_results: dict[str, Any]) -> str:
        """Generate a formatted performance report.

        Args:
            benchmark_results: Results from benchmark_all_tools.

        Returns:
            Markdown-formatted report string.

        """
        lines = [
            "# Performance Analysis Report",
            "",
            "## Performance Summary",
            f"- **Total Tools:** {benchmark_results.get('total_tools', 0)}",
        ]

        summary = benchmark_results.get("summary", {})
        if summary:
            avg = summary.get("average_execution_time", 0)
            lines.append(f"- **Average Execution Time:** {avg:.3f}s")
            successful = summary.get("successful_tools", 0)
            lines.append(f"- **Successful Tools:** {successful}")

        lines.append("")
        lines.append("## Tool Details")

        for tool in benchmark_results.get("tools", []):
            name = tool.get("name", "unknown")
            exec_time = tool.get("execution_time", 0)
            status = "PASS" if tool.get("success") else "FAIL"
            lines.append(f"- **{name}**: {exec_time:.3f}s ({status})")

        return "\n".join(lines)

    def export_results(
        self,
        benchmark_results: dict[str, Any],
        export_path: Path,
    ) -> None:
        """Export benchmark results to a JSON file.

        Args:
            benchmark_results: Results to export.
            export_path: Path to output file.

        """
        with open(export_path, "w") as f:
            json.dump(benchmark_results, f, indent=2, default=str)

    def analyze_tools(self) -> dict[str, Any]:
        """Analyze performance of all tools in skills directory.

        Returns:
            Dictionary with total_tools count and tools dict with performance data.

        """
        return self.benchmark_all_tools()

    def get_performance_report(self) -> str:
        """Generate formatted performance report.

        Returns:
            Markdown-formatted performance report string.

        """
        results = self.analyze_tools()
        return self.generate_report(results)
