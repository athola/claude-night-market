"""Phase 2: Performance & Improvement Analysis module.

Analyzes the skill execution logs abstract's hooks write to identify:
- Unstable skills (stability_gap > 0.3)
- Recent failure patterns
- Low success rates (< 80%)
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def _parse_timestamp(text: str) -> datetime | None:
    """Parse a log timestamp as an aware datetime, or None if unreadable.

    A timestamp without an offset is read as UTC so it compares with the
    aware cutoff. The skill logger itself writes "+00:00".
    """
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


# Session-id prefixes of test and dogfood harnesses, matching abstract's
# aggregate_skill_logs. Fixture runs once wrote into the live store
# (Discussion #654), and those entries are still on disk.
_SYNTHETIC_SESSION_PREFIXES = ("test-", "dogfood-", "fixture-")


def _is_synthetic(entry: dict[str, Any]) -> bool:
    context = entry.get("context")
    session = context.get("session_id", "") if isinstance(context, dict) else ""
    return bool(session) and session.startswith(_SYNTHETIC_SESSION_PREFIXES)


def _claude_home() -> Path:
    """Return the root abstract writes skill logs under.

    CLAUDE_CONFIG_DIR is the variable Claude Code documents for relocating
    its config dir, so it wins over CLAUDE_HOME, this repository's own
    override. An empty value counts as unset.
    """
    for name in ("CLAUDE_CONFIG_DIR", "CLAUDE_HOME"):
        value = os.environ.get(name)
        if value:
            return Path(value)
    return Path.home() / ".claude"


class PerformanceAnalyzer:
    """Analyze skill execution metrics."""

    STABILITY_GAP_THRESHOLD = 0.3
    SUCCESS_RATE_THRESHOLD = 0.8

    def __init__(self, log_dir: Path | None = None):
        """Initialize analyzer with optional custom log directory."""
        self.log_dir = log_dir or _claude_home() / "skills" / "logs"

    def analyze_plugin(self, plugin_name: str, days: int = 7) -> dict[str, Any]:
        """Analyze performance metrics for a specific plugin.

        Args:
            plugin_name: Name of the plugin to analyze
            days: Number of days to look back for logs (default: 7)

        Returns:
            Dict with unstable_skills, recent_failures, and low_success_rate lists

        """
        performance_data: dict[str, Any] = {
            "unstable_skills": [],
            "recent_failures": [],
            "low_success_rate": [],
        }

        if not self.log_dir.exists():
            return performance_data

        # Aware, because the skill logger writes "+00:00" timestamps and a
        # naive cutoff cannot be compared with them.
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
        # The logger writes <plugin>/<skill>/<date>.jsonl.
        log_files = list(self.log_dir.rglob("*.jsonl"))

        if not log_files:
            return performance_data

        skill_stats = self._aggregate_stats(log_files, plugin_name, cutoff_date)
        return self._analyze_stats(skill_stats)

    def _aggregate_stats(
        self, log_files: list[Path], plugin_name: str, cutoff_date: datetime
    ) -> dict[str, dict[str, Any]]:
        """Aggregate execution statistics from log files."""
        skill_stats: dict[str, dict[str, Any]] = {}

        for log_file in log_files:
            try:
                for line in log_file.read_text(encoding="utf-8").strip().split("\n"):
                    if not line:
                        continue

                    entry = json.loads(line)
                    skill = entry.get("skill", "")

                    if not skill.startswith(f"{plugin_name}:") or _is_synthetic(entry):
                        continue

                    # Check timestamp
                    timestamp = _parse_timestamp(entry.get("timestamp", ""))
                    if timestamp is not None and timestamp < cutoff_date:
                        continue

                    # Initialize stats if needed
                    if skill not in skill_stats:
                        skill_stats[skill] = {
                            "success": 0,
                            "failure": 0,
                            "latest_gap": None,
                        }

                    # Track outcomes
                    outcome = entry.get("outcome", "unknown")
                    if outcome == "success":
                        skill_stats[skill]["success"] += 1
                    elif outcome in ["failure", "error"]:
                        skill_stats[skill]["failure"] += 1

                    # Each entry records the gap as of its own run, so the
                    # newest one is the current reading. Averaging them kept
                    # a recovered skill flagged.
                    metrics = entry.get("continual_metrics")
                    if isinstance(metrics, dict) and "stability_gap" in metrics:
                        when = timestamp or datetime.min.replace(tzinfo=timezone.utc)
                        latest = skill_stats[skill]["latest_gap"]
                        if latest is None or when >= latest[0]:
                            skill_stats[skill]["latest_gap"] = (
                                when,
                                metrics["stability_gap"],
                            )

            except (json.JSONDecodeError, OSError, KeyError):
                continue

        return skill_stats

    def _analyze_stats(self, skill_stats: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """Analyze aggregated statistics and extract issues."""
        performance_data: dict[str, Any] = {
            "unstable_skills": [],
            "recent_failures": [],
            "low_success_rate": [],
        }

        for skill, stats in skill_stats.items():
            total = stats["success"] + stats["failure"]
            if total == 0:
                continue

            success_rate = stats["success"] / total

            # Check unstable skills (stability_gap > 0.3)
            if stats["latest_gap"] is not None:
                gap = stats["latest_gap"][1]
                if gap > self.STABILITY_GAP_THRESHOLD:
                    performance_data["unstable_skills"].append(
                        {"skill": skill, "stability_gap": round(gap, 2)}
                    )

            # Check low success rate
            if success_rate < self.SUCCESS_RATE_THRESHOLD:
                performance_data["low_success_rate"].append(
                    {"skill": skill, "success_rate": round(success_rate, 2)}
                )

            # Check recent failures
            if stats["failure"] > 0:
                performance_data["recent_failures"].append(
                    {"skill": skill, "failures": stats["failure"]}
                )

        return performance_data
