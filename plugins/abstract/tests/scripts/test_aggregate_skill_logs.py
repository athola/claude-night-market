"""Tests for the aggregate_skill_logs script.

Feature: Skill execution log aggregation
    As a developer
    I want log aggregation utilities tested
    So that metrics and issue detection are reliable
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

from aggregate_skill_logs import (
    AggregationResult,
    SkillLogSummary,
    _is_synthetic_session,
    aggregate_logs,
    calculate_skill_metrics,
    detect_high_impact_issues,
    detect_low_rated_skills,
    detect_slow_skills,
    format_high_impact_issues,
    format_low_rated_skills,
    format_signal_coverage,
    format_skill_summary,
    format_slow_skills,
    generate_learnings_md,
    get_learnings_path,
    get_log_directory,
    load_log_entries,
)
from aggregate_skill_logs import (
    main as aggregate_main,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_entry(  # noqa: PLR0913 - test factory with many optional fields for flexible fixture creation
    outcome: str = "success",
    *,
    duration_ms: int = 1000,
    rating: float | None = None,
    friction: list[str] | None = None,
    suggestions: list[str] | None = None,
    error: str | None = None,
) -> dict:
    entry: dict = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "outcome": outcome,
        "duration_ms": duration_ms,
    }
    if rating is not None or friction is not None or suggestions is not None:
        entry["qualitative_evaluation"] = {}
        if rating is not None:
            entry["qualitative_evaluation"]["rating"] = rating
        if friction is not None:
            entry["qualitative_evaluation"]["friction_points"] = friction
        if suggestions is not None:
            entry["qualitative_evaluation"]["improvement_suggestions"] = suggestions
    if error is not None:
        entry["error"] = error
    return entry


def _make_metrics(  # noqa: PLR0913 - test factory mirrors SkillLogSummary fields for flexible fixture creation
    skill: str = "myplugin:my-skill",
    *,
    total: int = 10,
    success: int = 8,
    failure: int = 2,
    partial: int = 0,
    avg_duration: float = 500.0,
    max_duration: int = 1000,
    success_rate: float = 80.0,
    avg_rating: float | None = None,
    duration_samples: int = 1,
    common_friction: list[str] | None = None,
    improvement_suggestions: list[str] | None = None,
    recent_errors: list[str] | None = None,
) -> SkillLogSummary:
    plugin, skill_name = skill.split(":", 1)
    return SkillLogSummary(
        skill=skill,
        plugin=plugin,
        skill_name=skill_name,
        total_executions=total,
        success_count=success,
        failure_count=failure,
        partial_count=partial,
        avg_duration_ms=avg_duration,
        max_duration_ms=max_duration,
        success_rate=success_rate,
        avg_rating=avg_rating,
        duration_samples=duration_samples,
        common_friction=common_friction or [],
        improvement_suggestions=improvement_suggestions or [],
        recent_errors=recent_errors or [],
    )


# ---------------------------------------------------------------------------
# Tests: get_log_directory / get_learnings_path
# ---------------------------------------------------------------------------


class TestGetLogDirectory:
    """Feature: Log directory resolution

    As a developer
    I want the log directory resolved from the environment
    So that tests and production use the same logic
    """

    @pytest.mark.unit
    def test_returns_path_under_claude_home_env(self, tmp_path: Path) -> None:
        """Scenario: CLAUDE_HOME env var is respected
        Given CLAUDE_HOME is set to a custom path
        When get_log_directory is called
        Then the result is inside that custom path
        """
        original = os.environ.get("CLAUDE_HOME")
        os.environ["CLAUDE_HOME"] = str(tmp_path)
        try:
            result = get_log_directory()
            assert str(tmp_path) in str(result)
            assert result.name == "logs"
        finally:
            if original is None:
                del os.environ["CLAUDE_HOME"]
            else:
                os.environ["CLAUDE_HOME"] = original

    @pytest.mark.unit
    def test_defaults_to_home_dot_claude_when_claude_home_unset(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: Without CLAUDE_HOME the log directory is under ~/.claude
        Given CLAUDE_HOME is unset and HOME points at a temp directory
        When get_log_directory is called without create
        Then the result is HOME/.claude/skills/logs and nothing is created
        """
        monkeypatch.delenv("CLAUDE_HOME", raising=False)
        monkeypatch.setenv("HOME", str(tmp_path))
        result = get_log_directory()
        assert result == tmp_path / ".claude" / "skills" / "logs"
        assert not result.exists()

    @pytest.mark.unit
    def test_get_learnings_path_returns_path_object(self) -> None:
        """Scenario: get_learnings_path returns a Path
        Given no special environment setup
        When get_learnings_path is called
        Then the result is a Path ending in LEARNINGS.md
        """
        result = get_learnings_path()
        assert isinstance(result, Path)
        assert result.name == "LEARNINGS.md"


# ---------------------------------------------------------------------------
# Tests: calculate_skill_metrics
# ---------------------------------------------------------------------------


class TestCalculateSkillLogSummary:
    """Feature: Per-skill metric calculation

    As a developer
    I want skill metrics computed from log entries
    So that issue detection has accurate data
    """

    @pytest.mark.unit
    def test_all_successes_yields_100_percent_rate(self) -> None:
        """Scenario: All successful entries give 100% success rate
        Given 5 success entries
        When calculate_skill_metrics is called
        Then success_rate is 100.0
        """
        entries = [_make_entry("success") for _ in range(5)]
        metrics = calculate_skill_metrics("myplugin:my-skill", entries)
        assert metrics.success_rate == 100.0
        assert metrics.success_count == 5
        assert metrics.failure_count == 0

    @pytest.mark.unit
    def test_all_failures_yields_zero_success_rate(self) -> None:
        """Scenario: All failing entries give 0% success rate
        Given 3 failure entries
        When calculate_skill_metrics is called
        Then success_rate is 0.0
        """
        entries = [_make_entry("failure", error="boom") for _ in range(3)]
        metrics = calculate_skill_metrics("myplugin:my-skill", entries)
        assert metrics.success_rate == 0.0
        assert metrics.failure_count == 3

    @pytest.mark.unit
    def test_empty_entries_returns_zero_metrics(self) -> None:
        """Scenario: No entries yields zero/None metrics
        Given an empty entries list
        When calculate_skill_metrics is called
        Then all numeric fields are 0 and avg_rating is None
        """
        metrics = calculate_skill_metrics("myplugin:my-skill", [])
        assert metrics.total_executions == 0
        assert metrics.success_rate == 0.0
        assert metrics.avg_rating is None
        assert metrics.avg_duration_ms == 0.0

    @pytest.mark.unit
    def test_duration_stats_computed_correctly(self) -> None:
        """Scenario: Duration statistics are mean and max
        Given entries with durations 100ms, 200ms, 300ms
        When calculate_skill_metrics is called
        Then avg_duration_ms is 200.0 and max_duration_ms is 300
        """
        entries = [
            _make_entry(duration_ms=100),
            _make_entry(duration_ms=200),
            _make_entry(duration_ms=300),
        ]
        metrics = calculate_skill_metrics("myplugin:my-skill", entries)
        assert metrics.avg_duration_ms == 200.0
        assert metrics.max_duration_ms == 300

    @pytest.mark.unit
    def test_rating_averaged_from_evaluations(self) -> None:
        """Scenario: Ratings are averaged across evaluations
        Given entries with ratings 2.0 and 4.0
        When calculate_skill_metrics is called
        Then avg_rating is 3.0
        """
        entries = [
            _make_entry(rating=2.0),
            _make_entry(rating=4.0),
        ]
        metrics = calculate_skill_metrics("myplugin:my-skill", entries)
        assert metrics.avg_rating == pytest.approx(3.0)

    @pytest.mark.unit
    def test_friction_points_aggregated(self) -> None:
        """Scenario: Friction points are collected from all evaluations
        Given two entries each with a friction point
        When calculate_skill_metrics is called
        Then common_friction contains at least one point
        """
        entries = [
            _make_entry(friction=["slow"], rating=3.0),
            _make_entry(friction=["slow"], rating=3.0),
        ]
        metrics = calculate_skill_metrics("myplugin:my-skill", entries)
        assert "slow" in metrics.common_friction

    @pytest.mark.unit
    def test_recent_errors_collected(self) -> None:
        """Scenario: Failure errors are stored in recent_errors
        Given a failure entry with a specific error message
        When calculate_skill_metrics is called
        Then recent_errors contains that message
        """
        entries = [_make_entry("failure", error="connection refused")]
        metrics = calculate_skill_metrics("myplugin:my-skill", entries)
        assert "connection refused" in metrics.recent_errors

    @pytest.mark.unit
    def test_skill_name_parsed_correctly(self) -> None:
        """Scenario: Plugin and skill name are split on first colon
        Given skill key 'abstract:skill-auditor'
        When calculate_skill_metrics is called
        Then plugin is 'abstract' and skill_name is 'skill-auditor'
        """
        metrics = calculate_skill_metrics("abstract:skill-auditor", [])
        assert metrics.plugin == "abstract"
        assert metrics.skill_name == "skill-auditor"

    @pytest.mark.unit
    def test_partial_outcomes_counted(self) -> None:
        """Scenario: Partial outcomes are tracked separately
        Given one partial entry
        When calculate_skill_metrics is called
        Then partial_count is 1
        """
        entries = [_make_entry("partial")]
        metrics = calculate_skill_metrics("myplugin:my-skill", entries)
        assert metrics.partial_count == 1


# ---------------------------------------------------------------------------
# Tests: detect_high_impact_issues
# ---------------------------------------------------------------------------


class TestDetectHighImpactIssues:
    """Feature: High-impact issue detection

    As a developer
    I want skills with high failure rates or low ratings flagged
    So that I know which skills need immediate attention
    """

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("metrics_kwargs", "expected_type", "should_contain"),
        [
            (
                {"total": 10, "success": 2, "failure": 8, "success_rate": 20.0},
                "high_failure_rate",
                True,
            ),
            (
                {"avg_rating": 2.0},
                "low_rating",
                True,
            ),
            (
                {"total": 3, "success": 0, "failure": 3, "success_rate": 0.0},
                "high_failure_rate",
                False,
            ),
            (
                {"total": 20, "success": 9, "failure": 11, "success_rate": 45.0},
                "excessive_failures",
                True,
            ),
        ],
        ids=[
            "high-failure-rate-flagged",
            "low-rating-flagged",
            "few-executions-not-flagged",
            "excessive-failures-flagged",
        ],
    )
    def test_issue_detection_by_metrics(
        self, metrics_kwargs, expected_type, should_contain
    ) -> None:
        """Scenario: Issue detection responds correctly to metric thresholds.
        Given skill metrics with specific characteristics
        When detect_high_impact_issues is called
        Then the expected issue type is or is not present
        """
        metrics = _make_metrics(**metrics_kwargs)
        issues = detect_high_impact_issues({"p:s": metrics})
        types = [i["type"] for i in issues]
        if should_contain:
            assert expected_type in types
        else:
            assert expected_type not in types

    @pytest.mark.unit
    def test_partial_outcomes_are_not_failures(self) -> None:
        """Three successes and two partials report no high failure rate."""
        metrics = _make_metrics(
            total=5, success=3, failure=0, partial=2, success_rate=60.0
        )
        issues = detect_high_impact_issues({"p:s": metrics})
        assert "high_failure_rate" not in [i["type"] for i in issues]

    @pytest.mark.unit
    def test_two_failures_in_five_is_a_high_failure_rate(self) -> None:
        metrics = _make_metrics(total=5, success=3, failure=2, success_rate=60.0)
        issues = detect_high_impact_issues({"p:s": metrics})
        assert "high_failure_rate" in [i["type"] for i in issues]

    @pytest.mark.unit
    def test_no_issues_for_healthy_skill(self) -> None:
        """Scenario: Healthy skill produces no issues
        Given a skill with high success rate and no rating
        When detect_high_impact_issues is called
        Then no issues are returned
        """
        metrics = _make_metrics(total=20, success=19, failure=1, success_rate=95.0)
        issues = detect_high_impact_issues({"p:s": metrics})
        assert issues == []


# ---------------------------------------------------------------------------
# Tests: detect_slow_skills
# ---------------------------------------------------------------------------


class TestDetectSlowSkills:
    """Feature: Slow skill detection

    As a developer
    I want skills with high average duration flagged
    So that performance bottlenecks are visible
    """

    @pytest.mark.unit
    def test_slow_skill_detected(self) -> None:
        """Scenario: Skill exceeding threshold is flagged
        Given a skill with avg_duration_ms of 15000 (> 10000 default)
        When detect_slow_skills is called with default threshold
        Then the skill appears in the result
        """
        metrics = _make_metrics(avg_duration=15000.0, max_duration=20000)
        result = detect_slow_skills({"p:s": metrics})
        assert len(result) == 1
        assert result[0]["skill"] == "p:s"

    @pytest.mark.unit
    def test_fast_skill_not_flagged(self) -> None:
        """Scenario: Skill below threshold is not flagged
        Given a skill with avg_duration_ms of 500
        When detect_slow_skills is called
        Then no results are returned
        """
        metrics = _make_metrics(avg_duration=500.0)
        result = detect_slow_skills({"p:s": metrics})
        assert result == []

    @pytest.mark.unit
    def test_results_sorted_by_duration_descending(self) -> None:
        """Scenario: Results are sorted slowest first
        Given two slow skills with different durations
        When detect_slow_skills is called
        Then the slower skill appears first
        """
        slow = _make_metrics("p:slow", avg_duration=20000.0)
        slower = _make_metrics("p:slower", avg_duration=30000.0)
        result = detect_slow_skills({"p:slow": slow, "p:slower": slower})
        assert result[0]["avg_duration_ms"] > result[1]["avg_duration_ms"]

    @pytest.mark.unit
    def test_custom_threshold_respected(self) -> None:
        """Scenario: Custom threshold changes which skills are flagged
        Given a skill with avg_duration_ms of 5000
        When detect_slow_skills is called with threshold_ms=4000
        Then the skill is flagged
        """
        metrics = _make_metrics(avg_duration=5000.0)
        result = detect_slow_skills({"p:s": metrics}, threshold_ms=4000)
        assert len(result) == 1


# ---------------------------------------------------------------------------
# Tests: detect_low_rated_skills
# ---------------------------------------------------------------------------


class TestDetectLowRatedSkills:
    """Feature: Low-rated skill detection

    As a developer
    I want skills with poor user ratings surfaced
    So that qualitative feedback drives improvements
    """

    @pytest.mark.unit
    def test_low_rated_skill_detected(self) -> None:
        """Scenario: Skill with rating below threshold is flagged
        Given a skill with avg_rating of 3.0 (< default threshold 3.5)
        When detect_low_rated_skills is called
        Then it appears in the result
        """
        metrics = _make_metrics(avg_rating=3.0)
        result = detect_low_rated_skills({"p:s": metrics})
        assert len(result) == 1

    @pytest.mark.unit
    def test_skill_without_rating_not_flagged(self) -> None:
        """Scenario: Skill with no rating is not flagged
        Given a skill with avg_rating of None
        When detect_low_rated_skills is called
        Then no results are returned
        """
        metrics = _make_metrics(avg_rating=None)
        result = detect_low_rated_skills({"p:s": metrics})
        assert result == []

    @pytest.mark.unit
    def test_high_rated_skill_not_flagged(self) -> None:
        """Scenario: Skill above threshold is not flagged
        Given a skill with avg_rating of 4.5
        When detect_low_rated_skills is called
        Then no results are returned
        """
        metrics = _make_metrics(avg_rating=4.5)
        result = detect_low_rated_skills({"p:s": metrics})
        assert result == []

    @pytest.mark.unit
    def test_results_sorted_by_rating_ascending(self) -> None:
        """Scenario: Results are sorted by rating ascending (worst first)
        Given two low-rated skills with different ratings
        When detect_low_rated_skills is called
        Then the lowest-rated skill appears first
        """
        bad = _make_metrics("p:bad", avg_rating=2.0)
        mediocre = _make_metrics("p:mediocre", avg_rating=3.0)
        result = detect_low_rated_skills({"p:bad": bad, "p:mediocre": mediocre})
        assert result[0]["rating"] < result[1]["rating"]


# ---------------------------------------------------------------------------
# Tests: load_log_entries
# ---------------------------------------------------------------------------


class TestLoadLogEntries:
    """Feature: Log file loading

    As a developer
    I want log entries loaded from JSONL files
    So that metrics can be calculated from stored data
    """

    @pytest.mark.unit
    def test_loads_recent_entries(self, tmp_path: Path) -> None:
        """Scenario: Recent JSONL entries are loaded
        Given a JSONL log file with a recent entry
        When load_log_entries is called
        Then the entry is returned
        """
        plugin_dir = tmp_path / "myplugin"
        skill_dir = plugin_dir / "my-skill"
        skill_dir.mkdir(parents=True)

        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "outcome": "success",
            "duration_ms": 500,
        }
        log_file = skill_dir / "log.jsonl"
        log_file.write_text(json.dumps(entry) + "\n")

        result = load_log_entries(tmp_path, days_back=7)
        assert "myplugin:my-skill" in result
        assert len(result["myplugin:my-skill"]) == 1

    @pytest.mark.unit
    def test_empty_directory_returns_empty_dict(self, tmp_path: Path) -> None:
        """Scenario: Empty log directory returns empty dict
        Given a log directory with no files
        When load_log_entries is called
        Then an empty dict is returned
        """
        result = load_log_entries(tmp_path, days_back=7)
        assert result == {}

    @pytest.mark.unit
    def test_malformed_json_skipped(
        self, tmp_path: Path, capsys: pytest.CaptureFixture
    ) -> None:
        """Scenario: Malformed JSONL lines are skipped with a warning
        Given a JSONL file containing invalid JSON
        When load_log_entries is called
        Then no exception is raised and the bad line is skipped
        """
        plugin_dir = tmp_path / "myplugin"
        skill_dir = plugin_dir / "my-skill"
        skill_dir.mkdir(parents=True)
        log_file = skill_dir / "bad.jsonl"
        log_file.write_text("{not valid json}\n")

        result = load_log_entries(tmp_path, days_back=7)
        assert result == {"myplugin:my-skill": []}

    @pytest.mark.unit
    def test_malformed_entry_does_not_discard_valid_entries(
        self, tmp_path: Path
    ) -> None:
        """Scenario: One bad entry in a JSONL file does not drop the rest
        Given a JSONL file with a malformed entry between two valid ones
        When load_log_entries is called
        Then the two valid entries are loaded and only the bad one is skipped
        """
        skill_dir = tmp_path / "testplugin" / "testskill"
        skill_dir.mkdir(parents=True)

        good_ts = datetime.now(timezone.utc).isoformat()
        lines = [
            json.dumps(
                {"timestamp": good_ts, "outcome": "success", "duration_ms": 100}
            ),
            '{"timestamp": "not-a-date", "outcome": "success"}',
            json.dumps(
                {"timestamp": good_ts, "outcome": "failure", "duration_ms": 200}
            ),
        ]
        (skill_dir / "2026-03-25.jsonl").write_text("\n".join(lines) + "\n")

        result = load_log_entries(tmp_path, days_back=30)
        assert "testplugin:testskill" in result
        assert len(result["testplugin:testskill"]) == 2


# ---------------------------------------------------------------------------
# Tests: format_high_impact_issues
# ---------------------------------------------------------------------------


class TestFormatHighImpactIssues:
    """Feature: Formatting high-impact issues for LEARNINGS.md

    As a developer
    I want issues formatted as markdown
    So that LEARNINGS.md is human-readable
    """

    @pytest.mark.unit
    def test_empty_issues_returns_section_header(self) -> None:
        """Scenario: Empty issues list still returns section header
        Given an empty issues list
        When format_high_impact_issues is called
        Then the result contains the section header
        """
        lines = format_high_impact_issues([])
        assert any("High-Impact Issues" in line for line in lines)

    @pytest.mark.unit
    def test_single_issue_included(self) -> None:
        """Scenario: A single issue is included in the output
        Given one high-failure-rate issue
        When format_high_impact_issues is called
        Then the skill name appears in the output
        """
        issue = {
            "skill": "p:my-skill",
            "type": "high_failure_rate",
            "severity": "high",
            "metric": "20.0% success rate",
            "detail": "8/10 failures",
            "errors": ["timeout"],
        }
        lines = format_high_impact_issues([issue])
        text = "\n".join(lines)
        assert "p:my-skill" in text

    @pytest.mark.unit
    def test_returns_list_of_strings(self) -> None:
        """Scenario: Return value is a list of strings
        Given any issues list
        When format_high_impact_issues is called
        Then all items are strings
        """
        result = format_high_impact_issues([])
        assert all(isinstance(line, str) for line in result)


# ---------------------------------------------------------------------------
# Tests: load_log_entries with non-dir entries
# ---------------------------------------------------------------------------


class TestLoadLogEntriesNonDir:
    """Test load_log_entries skips non-directory entries."""

    @pytest.mark.unit
    def test_non_dir_plugin_entry_skipped(self, tmp_path: Path) -> None:
        """Files at plugin dir level are skipped."""
        (tmp_path / "not-a-dir.txt").write_text("ignore me")
        result = load_log_entries(tmp_path, days_back=30)
        assert result == {}

    @pytest.mark.unit
    def test_non_dir_skill_entry_skipped(self, tmp_path: Path) -> None:
        """Files at skill level are skipped."""
        plugin_dir = tmp_path / "my-plugin"
        plugin_dir.mkdir()
        (plugin_dir / "not-a-skill.txt").write_text("ignore me")
        result = load_log_entries(tmp_path, days_back=30)
        assert result == {}

    @pytest.mark.unit
    def test_blank_line_in_jsonl_skipped(self, tmp_path: Path) -> None:
        """Blank lines in JSONL file are skipped without error."""
        plugin_dir = tmp_path / "my-plugin"
        skill_dir = plugin_dir / "my-skill"
        skill_dir.mkdir(parents=True)

        entry = _make_entry()
        log_file = skill_dir / "log.jsonl"
        log_file.write_text(json.dumps(entry) + "\n\n" + json.dumps(entry) + "\n")

        result = load_log_entries(tmp_path, days_back=30)
        assert "my-plugin:my-skill" in result
        assert len(result["my-plugin:my-skill"]) == 2


# ---------------------------------------------------------------------------
# Tests: format_slow_skills
# ---------------------------------------------------------------------------


class TestFormatSlowSkills:
    """Test format_slow_skills produces markdown table."""

    @pytest.mark.unit
    def test_empty_list_returns_header_only(self) -> None:
        """Empty slow_skills list returns section with header."""
        result = format_slow_skills([])
        assert isinstance(result, list)
        assert any("Slow Execution" in line for line in result)

    @pytest.mark.unit
    def test_slow_skill_appears_in_table(self) -> None:
        """Slow skill entry appears in table rows."""
        slow_skills = [
            {
                "skill": "my-plugin:slow-skill",
                "avg_duration_ms": 15000.0,
                "max_duration_ms": 30000,
                "executions": 5,
            }
        ]
        result = format_slow_skills(slow_skills)
        combined = "\n".join(result)
        assert "slow-skill" in combined
        assert "15.0" in combined

    @pytest.mark.unit
    def test_at_most_10_slow_skills_shown(self) -> None:
        """Only up to 10 slow skills are included."""
        slow_skills = [
            {
                "skill": f"p:skill-{i}",
                "avg_duration_ms": float(10000 + i * 100),
                "max_duration_ms": 20000,
                "executions": i + 1,
            }
            for i in range(15)
        ]
        result = format_slow_skills(slow_skills)
        data_rows = [
            line
            for line in result
            if line.startswith("| `") and "skill" not in line.lower()
        ]
        assert len(data_rows) <= 10


# ---------------------------------------------------------------------------
# Tests: format_low_rated_skills
# ---------------------------------------------------------------------------


class TestFormatLowRatedSkills:
    """Test format_low_rated_skills produces markdown sections."""

    @pytest.mark.unit
    def test_empty_list_returns_header(self) -> None:
        """Empty list returns section header."""
        result = format_low_rated_skills([])
        assert isinstance(result, list)
        assert any("Low User Ratings" in line for line in result)

    @pytest.mark.unit
    def test_skill_with_friction_and_suggestions(self) -> None:
        """Skill with friction and suggestions appears in output."""
        low_rated = [
            {
                "skill": "p:bad-skill",
                "rating": 2.5,
                "friction": ["too slow", "confusing output"],
                "suggestions": ["add examples", "improve docs"],
            }
        ]
        result = format_low_rated_skills(low_rated)
        combined = "\n".join(result)
        assert "bad-skill" in combined
        assert "2.5" in combined
        assert "too slow" in combined
        assert "add examples" in combined

    @pytest.mark.unit
    def test_skill_without_friction_or_suggestions(self) -> None:
        """Skill without friction/suggestions doesn't crash."""
        low_rated = [
            {
                "skill": "p:plain-skill",
                "rating": 2.0,
                "friction": [],
                "suggestions": [],
            }
        ]
        result = format_low_rated_skills(low_rated)
        assert isinstance(result, list)
        assert any("plain-skill" in line for line in result)


# ---------------------------------------------------------------------------
# Tests: format_high_impact_issues with errors and friction
# ---------------------------------------------------------------------------


class TestFormatHighImpactIssuesWithErrors:
    """Test format_high_impact_issues includes errors and friction."""

    @pytest.mark.unit
    def test_issue_with_errors_shown(self) -> None:
        """Issue with errors list includes error entries."""
        issues = [
            {
                "skill": "p:failing-skill",
                "type": "high_failure_rate",
                "severity": "high",
                "metric": "success_rate",
                "detail": "30% success rate",
                "errors": ["error message 1", "error message 2"],
                "friction": [],
            }
        ]
        result = format_high_impact_issues(issues)
        combined = "\n".join(result)
        assert "error message 1" in combined

    @pytest.mark.unit
    def test_issue_with_friction_shown(self) -> None:
        """Issue with friction list includes friction entries."""
        issues = [
            {
                "skill": "p:slow-skill",
                "type": "high_failure_rate",
                "severity": "medium",
                "metric": "success_rate",
                "detail": "50% success",
                "errors": [],
                "friction": ["hard to use", "unclear output"],
            }
        ]
        result = format_high_impact_issues(issues)
        combined = "\n".join(result)
        assert "hard to use" in combined


# ---------------------------------------------------------------------------
# Tests: format_skill_summary
# ---------------------------------------------------------------------------


class TestFormatSkillSummary:
    """Test format_skill_summary creates table from metrics."""

    @pytest.mark.unit
    def test_metric_with_rating_shows_rating(self) -> None:
        """Skill with avg_rating shows rating in table."""
        metrics = {
            "p:good-skill": _make_metrics(
                skill="p:good-skill", avg_rating=4.5, total=10, success=9
            )
        }
        result = format_skill_summary(metrics)
        combined = "\n".join(result)
        assert "4.5" in combined

    @pytest.mark.unit
    def test_metric_without_rating_shows_na(self) -> None:
        """Skill without avg_rating shows N/A."""
        metrics = {
            "p:unrated-skill": _make_metrics(skill="p:unrated-skill", avg_rating=None)
        }
        result = format_skill_summary(metrics)
        combined = "\n".join(result)
        assert "N/A" in combined

    @pytest.mark.unit
    def test_top_20_skills_maximum(self) -> None:
        """Only top 20 skills by executions shown."""
        metrics = {
            f"p:skill-{i}": _make_metrics(skill=f"p:skill-{i}", total=i + 1)
            for i in range(25)
        }
        result = format_skill_summary(metrics)
        data_rows = [
            line for line in result if line.startswith("| `") and "Skill" not in line
        ]
        assert len(data_rows) <= 20


# ---------------------------------------------------------------------------
# Tests: format_signal_coverage
# ---------------------------------------------------------------------------


def _make_result(  # noqa: PLR0913 - test factory mirrors AggregationResult fields for flexible fixture creation
    *,
    skills_analyzed: int = 1,
    total_executions: int = 10,
    rated_executions: int = 0,
    dispatch_bound_skills: list[str] | None = None,
    untimed_skills: list[str] | None = None,
    slow_skills: list[dict] | None = None,
    low_rated_skills: list[dict] | None = None,
) -> AggregationResult:
    return AggregationResult(
        timestamp=datetime.now(timezone.utc),
        skills_analyzed=skills_analyzed,
        total_executions=total_executions,
        high_impact_issues=[],
        slow_skills=slow_skills or [],
        low_rated_skills=low_rated_skills or [],
        metrics_by_skill={},
        rated_executions=rated_executions,
        dispatch_bound_skills=dispatch_bound_skills or [],
        untimed_skills=untimed_skills or [],
    )


class TestFormatSignalCoverage:
    """Test format_signal_coverage separates missing signal from clean data."""

    @pytest.mark.unit
    def test_zero_rated_executions_marked_not_measured(self) -> None:
        """Scenario: no execution carries a qualitative evaluation.
        Given an aggregation over 108 executions with 0 rated
        When format_signal_coverage is called
        Then the ratings line reports it as not measured
        """
        lines = format_signal_coverage(
            _make_result(skills_analyzed=32, total_executions=108)
        )
        text = "\n".join(lines)
        assert "Signal Coverage" in text
        assert "not measured" in text
        assert "0 of 108" in text

    @pytest.mark.unit
    def test_rated_executions_reported_as_coverage(self) -> None:
        """Scenario: some executions carry evaluations.
        Given 5 of 20 executions rated
        When format_signal_coverage is called
        Then the ratings line reports the coverage instead of a warning
        """
        lines = format_signal_coverage(
            _make_result(total_executions=20, rated_executions=5)
        )
        text = "\n".join(lines)
        assert "5 of 20 executions carry an evaluation" in text
        assert "not measured" not in text

    @pytest.mark.unit
    def test_dispatch_bound_skills_explain_dead_slow_detector(self) -> None:
        """Scenario: every duration sample is dispatch-bound.
        Given 2 of 3 skills averaging under the dispatch floor
        When format_signal_coverage is called
        Then the durations line states the slow detector cannot fire
        """
        lines = format_signal_coverage(
            _make_result(skills_analyzed=3, dispatch_bound_skills=["p:fast", "p:quick"])
        )
        text = "\n".join(lines)
        assert "2 of 3 skills" in text
        assert "cannot fire" in text

    @pytest.mark.unit
    def test_no_dispatch_bound_skills_reports_durations_usable(self) -> None:
        """Scenario: all durations are above the dispatch floor.
        Given no dispatch-bound skills
        When format_signal_coverage is called
        Then the durations line makes no claim about a dead detector
        """
        text = "\n".join(format_signal_coverage(_make_result()))
        assert "cannot fire" not in text


# ---------------------------------------------------------------------------
# Tests: generate_learnings_md
# ---------------------------------------------------------------------------


class TestGenerateLearningsMd:
    """Test generate_learnings_md creates complete markdown."""

    @pytest.mark.unit
    def test_empty_result_generates_string(self) -> None:
        """Empty result still generates markdown."""
        result = AggregationResult(
            timestamp=datetime.now(timezone.utc),
            skills_analyzed=0,
            total_executions=0,
            high_impact_issues=[],
            slow_skills=[],
            low_rated_skills=[],
            metrics_by_skill={},
        )
        content = generate_learnings_md(result)
        assert isinstance(content, str)
        assert "Skill Performance Learnings" in content

    @pytest.mark.unit
    def test_with_existing_pinned_includes_section(self) -> None:
        """Existing pinned content is preserved."""
        result = AggregationResult(
            timestamp=datetime.now(timezone.utc),
            skills_analyzed=0,
            total_executions=0,
            high_impact_issues=[],
            slow_skills=[],
            low_rated_skills=[],
            metrics_by_skill={},
        )
        content = generate_learnings_md(result, existing_pinned="My pinned note.")
        assert "Pinned Learnings" in content
        assert "My pinned note." in content

    @pytest.mark.unit
    def test_output_opens_with_frontmatter_carrying_a_description(self) -> None:
        """LEARNINGS.md lives in ~/.claude/skills, and skill sync copies it
        to Cursor and Codex, which reject a skill without a description.
        """
        result = AggregationResult(
            timestamp=datetime.now(timezone.utc),
            skills_analyzed=0,
            total_executions=0,
            high_impact_issues=[],
            slow_skills=[],
            low_rated_skills=[],
            metrics_by_skill={},
        )
        content = generate_learnings_md(result)

        assert content.startswith("---\n")
        frontmatter, body = content[4:].split("\n---\n", 1)
        description = yaml.safe_load(frontmatter)["description"]
        assert isinstance(description, str)
        assert 0 < len(description) <= 1024
        assert body.lstrip().startswith("# Skill Performance Learnings")

    @pytest.mark.unit
    def test_with_high_impact_issues_includes_section(self) -> None:
        """Issues in result cause High-Impact Issues section."""
        result = AggregationResult(
            timestamp=datetime.now(timezone.utc),
            skills_analyzed=1,
            total_executions=5,
            high_impact_issues=[
                {
                    "skill": "p:bad",
                    "type": "high_failure_rate",
                    "severity": "high",
                    "metric": "success_rate",
                    "detail": "20% success",
                    "errors": [],
                    "friction": [],
                }
            ],
            slow_skills=[],
            low_rated_skills=[],
            metrics_by_skill={},
        )
        content = generate_learnings_md(result)
        assert "High-Impact Issues" in content

    @pytest.mark.unit
    def test_with_slow_skills_includes_section(self) -> None:
        """Slow skills in result cause Slow Execution section."""
        result = AggregationResult(
            timestamp=datetime.now(timezone.utc),
            skills_analyzed=1,
            total_executions=3,
            high_impact_issues=[],
            slow_skills=[
                {
                    "skill": "p:slow",
                    "avg_duration_ms": 15000.0,
                    "max_duration_ms": 20000,
                    "executions": 3,
                }
            ],
            low_rated_skills=[],
            metrics_by_skill={},
        )
        content = generate_learnings_md(result)
        assert "Slow Execution" in content

    @pytest.mark.unit
    def test_with_low_rated_skills_includes_section(self) -> None:
        """Low-rated skills in result cause Low User Ratings section."""
        result = AggregationResult(
            timestamp=datetime.now(timezone.utc),
            skills_analyzed=1,
            total_executions=5,
            high_impact_issues=[],
            slow_skills=[],
            low_rated_skills=[
                {"skill": "p:bad", "rating": 2.0, "friction": [], "suggestions": []}
            ],
            metrics_by_skill={},
        )
        content = generate_learnings_md(result)
        assert "Low User Ratings" in content

    @pytest.mark.unit
    def test_unrated_period_renders_explicit_not_measured_section(self) -> None:
        """Scenario: ratings absent rather than good.
        Given zero rated executions and no low-rated skills
        When generate_learnings_md is called
        Then Low User Ratings appears and states it was not measured
        """
        content = generate_learnings_md(_make_result(rated_executions=0))
        assert "Low User Ratings" in content
        assert "Not measured this period" in content

    @pytest.mark.unit
    def test_dispatch_bound_period_renders_explicit_slow_section(self) -> None:
        """Scenario: durations too short to feed the slow detector.
        Given dispatch-bound skills and no slow skills
        When generate_learnings_md is called
        Then Slow Execution appears and states it was not measured
        """
        content = generate_learnings_md(_make_result(dispatch_bound_skills=["p:fast"]))
        assert "Slow Execution" in content
        assert "dispatch-bound" in content

    @pytest.mark.unit
    def test_coverage_section_always_present(self) -> None:
        """Scenario: every report states what it could see.
        Given any aggregation result
        When generate_learnings_md is called
        Then the Signal Coverage section is included
        """
        content = generate_learnings_md(_make_result())
        assert "Signal Coverage" in content


# ---------------------------------------------------------------------------
# Tests: aggregate_logs
# ---------------------------------------------------------------------------


class TestAggregateLogs:
    """Test aggregate_logs runs full pipeline."""

    @pytest.mark.unit
    def test_aggregate_logs_empty_dir(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: aggregate_logs with empty log dir returns empty result.
        Given an empty log directory
        When aggregate_logs is called
        Then skills_analyzed and total_executions are 0
        """
        mock_get_log_dir = Mock(return_value=tmp_path)
        monkeypatch.setattr(
            "aggregate_skill_logs.get_log_directory",
            mock_get_log_dir,
        )
        result = aggregate_logs(days_back=30)
        mock_get_log_dir.assert_called_once()
        assert result.skills_analyzed == 0
        assert result.total_executions == 0
        assert result.high_impact_issues == []

    @pytest.mark.unit
    def test_aggregate_logs_with_entries(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: aggregate_logs with entries returns skill metrics.
        Given a log directory with 10 entries (8 success, 2 failure)
        When aggregate_logs is called
        Then skills_analyzed is 1 and total_executions is 10
        """
        plugin_dir = tmp_path / "my-plugin"
        skill_dir = plugin_dir / "my-skill"
        skill_dir.mkdir(parents=True)

        entries = [_make_entry(outcome="success") for _ in range(8)] + [
            _make_entry(outcome="failure") for _ in range(2)
        ]
        log_file = skill_dir / "log.jsonl"
        log_file.write_text("\n".join(json.dumps(e) for e in entries))

        mock_get_log_dir = Mock(return_value=tmp_path)
        monkeypatch.setattr(
            "aggregate_skill_logs.get_log_directory",
            mock_get_log_dir,
        )
        result = aggregate_logs(days_back=30)
        mock_get_log_dir.assert_called_once()
        assert result.skills_analyzed == 1
        assert result.total_executions == 10

    @pytest.mark.unit
    def test_aggregate_logs_counts_rated_executions(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: only some executions carry an evaluation.
        Given 2 rated entries and 3 unrated entries
        When aggregate_logs is called
        Then rated_executions is 2
        """
        skill_dir = tmp_path / "my-plugin" / "my-skill"
        skill_dir.mkdir(parents=True)

        entries = [_make_entry(rating=4.0) for _ in range(2)] + [
            _make_entry() for _ in range(3)
        ]
        (skill_dir / "log.jsonl").write_text("\n".join(json.dumps(e) for e in entries))
        monkeypatch.setattr(
            "aggregate_skill_logs.get_log_directory", Mock(return_value=tmp_path)
        )

        result = aggregate_logs(days_back=30)
        assert result.rated_executions == 2

    @pytest.mark.unit
    def test_aggregate_logs_flags_dispatch_bound_skill(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: a skill's durations only cover dispatch.
        Given entries averaging 100ms, below the dispatch floor
        When aggregate_logs is called
        Then the skill is listed in dispatch_bound_skills
        """
        skill_dir = tmp_path / "my-plugin" / "my-skill"
        skill_dir.mkdir(parents=True)

        entries = [_make_entry(duration_ms=100) for _ in range(4)]
        (skill_dir / "log.jsonl").write_text("\n".join(json.dumps(e) for e in entries))
        monkeypatch.setattr(
            "aggregate_skill_logs.get_log_directory", Mock(return_value=tmp_path)
        )

        result = aggregate_logs(days_back=30)
        assert result.dispatch_bound_skills == ["my-plugin:my-skill"]
        assert result.slow_skills == []

    @pytest.mark.unit
    def test_aggregate_logs_does_not_flag_real_durations(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: durations plausibly cover real work.
        Given entries averaging 4000ms
        When aggregate_logs is called
        Then dispatch_bound_skills is empty
        """
        skill_dir = tmp_path / "my-plugin" / "my-skill"
        skill_dir.mkdir(parents=True)

        entries = [_make_entry(duration_ms=4000) for _ in range(4)]
        (skill_dir / "log.jsonl").write_text("\n".join(json.dumps(e) for e in entries))
        monkeypatch.setattr(
            "aggregate_skill_logs.get_log_directory", Mock(return_value=tmp_path)
        )

        result = aggregate_logs(days_back=30)
        assert result.dispatch_bound_skills == []


# ---------------------------------------------------------------------------
# Tests: main() function
# ---------------------------------------------------------------------------


class TestAggregateSkillLogsMain:
    """Test main() entry point."""

    @pytest.mark.unit
    def test_main_with_empty_log_dir(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: main() with empty log dir writes LEARNINGS.md.
        Given an empty log directory
        When main is called
        Then LEARNINGS.md is created
        """
        learnings_path = tmp_path / "LEARNINGS.md"
        mock_log_dir = Mock(return_value=tmp_path)
        mock_learnings = Mock(return_value=learnings_path)
        monkeypatch.setattr(
            "aggregate_skill_logs.get_log_directory",
            mock_log_dir,
        )
        monkeypatch.setattr(
            "aggregate_skill_logs.get_learnings_path",
            mock_learnings,
        )
        monkeypatch.setattr(sys, "argv", ["aggregate_skill_logs.py"])

        try:
            aggregate_main()
        except SystemExit as e:
            assert e.code in (0, 1)

        mock_log_dir.assert_called()
        mock_learnings.assert_called()
        assert learnings_path.exists()

    @pytest.mark.unit
    def test_main_with_existing_pinned_learnings(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: main() preserves existing pinned learnings.
        Given a LEARNINGS.md with pinned content
        When main is called
        Then the pinned section is preserved
        """
        learnings_path = tmp_path / "LEARNINGS.md"
        learnings_path.write_text(
            "# Learnings\n\n## Pinned Learnings\n\n"
            "Important note.\n\n## Other\n\nContent.\n"
        )
        mock_log_dir = Mock(return_value=tmp_path)
        mock_learnings = Mock(return_value=learnings_path)
        monkeypatch.setattr(
            "aggregate_skill_logs.get_log_directory",
            mock_log_dir,
        )
        monkeypatch.setattr(
            "aggregate_skill_logs.get_learnings_path",
            mock_learnings,
        )
        monkeypatch.setattr(sys, "argv", ["aggregate_skill_logs.py"])

        try:
            aggregate_main()
        except SystemExit as e:
            assert e.code in (0, 1)

        mock_log_dir.assert_called()
        mock_learnings.assert_called()
        new_content = learnings_path.read_text()
        assert "Pinned Learnings" in new_content

    @pytest.mark.unit
    def test_main_with_days_back_argument(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: main() with days_back argument uses specified period.
        Given a days_back CLI argument of 7
        When main is called
        Then it completes without error
        """
        learnings_path = tmp_path / "LEARNINGS.md"
        mock_log_dir = Mock(return_value=tmp_path)
        mock_learnings = Mock(return_value=learnings_path)
        monkeypatch.setattr(
            "aggregate_skill_logs.get_log_directory",
            mock_log_dir,
        )
        monkeypatch.setattr(
            "aggregate_skill_logs.get_learnings_path",
            mock_learnings,
        )
        monkeypatch.setattr(sys, "argv", ["aggregate_skill_logs.py", "7"])

        try:
            aggregate_main()
        except SystemExit as e:
            assert e.code in (0, 1)

        mock_log_dir.assert_called()

    @pytest.mark.unit
    def test_main_invalid_days_back_exits_1(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario: main() with invalid days_back exits 1.
        Given an invalid days_back argument 'abc'
        When main is called
        Then SystemExit with code 1 is raised
        """
        monkeypatch.setattr(sys, "argv", ["aggregate_skill_logs.py", "abc"])

        with pytest.raises(SystemExit) as exc_info:
            aggregate_main()
        assert exc_info.value.code == 1


# ---------------------------------------------------------------------------
# Synthetic session filter (issue #69 enrichment)
# ---------------------------------------------------------------------------


class TestIsSyntheticSession:
    """Predicate that flags log entries from synthetic harnesses."""

    @pytest.mark.unit
    def test_test_session_prefix_is_synthetic(self) -> None:
        entry = {"context": {"session_id": "test-session"}}
        assert _is_synthetic_session(entry) is True

    @pytest.mark.unit
    def test_test_dashed_id_is_synthetic(self) -> None:
        entry = {"context": {"session_id": "test-uuid-1234"}}
        assert _is_synthetic_session(entry) is True

    @pytest.mark.unit
    def test_dogfood_prefix_is_synthetic(self) -> None:
        entry = {"context": {"session_id": "dogfood-2026-04"}}
        assert _is_synthetic_session(entry) is True

    @pytest.mark.unit
    def test_real_session_is_not_synthetic(self) -> None:
        entry = {"context": {"session_id": "8a4f9c01-7e2b-4d3a-9b1e"}}
        assert _is_synthetic_session(entry) is False

    @pytest.mark.unit
    def test_missing_context_is_not_synthetic(self) -> None:
        # Real production logs may omit the context block entirely.
        # Filter must err on the side of including unknown entries.
        assert _is_synthetic_session({}) is False

    @pytest.mark.unit
    def test_empty_session_id_is_not_synthetic(self) -> None:
        entry = {"context": {"session_id": ""}}
        assert _is_synthetic_session(entry) is False

    @pytest.mark.unit
    def test_partial_match_inside_real_id_is_not_synthetic(self) -> None:
        # Substring match would false-positive on real UUIDs that
        # happen to contain "test" anywhere. Anchor at start.
        entry = {"context": {"session_id": "fast-est-uuid"}}
        assert _is_synthetic_session(entry) is False


class TestLoadLogEntriesFiltersSynthetic:
    """End-to-end: load_log_entries drops synthetic entries by default."""

    @pytest.mark.unit
    def test_default_excludes_synthetic_sessions(self, tmp_path: Path) -> None:
        log_dir = tmp_path / "logs"
        skill_dir = log_dir / "abstract" / "skill-auditor"
        skill_dir.mkdir(parents=True)
        log_file = skill_dir / "2026-04-23.jsonl"

        synthetic = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "skill": "abstract:skill-auditor",
            "outcome": "failure",
            "context": {"session_id": "test-session"},
        }
        real = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "skill": "abstract:skill-auditor",
            "outcome": "success",
            "context": {"session_id": "8a4f9c01-real-uuid"},
        }
        log_file.write_text(json.dumps(synthetic) + "\n" + json.dumps(real) + "\n")

        result = load_log_entries(log_dir, days_back=7)
        entries = result.get("abstract:skill-auditor", [])
        assert len(entries) == 1
        assert entries[0]["context"]["session_id"] == "8a4f9c01-real-uuid"

    @pytest.mark.unit
    def test_include_synthetic_flag_keeps_them(self, tmp_path: Path) -> None:
        # Tests and CI need to opt back in. Otherwise the existing
        # test corpus would become invisible to aggregation.
        log_dir = tmp_path / "logs"
        skill_dir = log_dir / "abstract" / "skill-auditor"
        skill_dir.mkdir(parents=True)
        log_file = skill_dir / "2026-04-23.jsonl"

        synthetic = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "skill": "abstract:skill-auditor",
            "outcome": "failure",
            "context": {"session_id": "test-session"},
        }
        log_file.write_text(json.dumps(synthetic) + "\n")

        result = load_log_entries(log_dir, days_back=7, include_synthetic=True)
        assert len(result.get("abstract:skill-auditor", [])) == 1


# ---------------------------------------------------------------------------
# Tests: signal coverage does not conflate absent samples with measured ones
# ---------------------------------------------------------------------------


class TestUnmeasuredDurationsAreNotCalledDispatchBound:
    """An absent duration sample is not a fast one.

    `avg_duration_ms` falls back to 0.0 when a skill has no `duration_ms`
    samples at all, and 0.0 is below every threshold. Classifying that as
    dispatch-bound rebuilds, inside the coverage section, the same
    conflation the section exists to remove: the report would state that a
    skill "averages under 250ms" when nothing was ever timed.
    """

    @pytest.mark.unit
    def test_a_skill_with_no_duration_samples_is_not_dispatch_bound(self) -> None:
        """Scenario: the logger never wrote a duration for this skill.
        Given entries that carry no duration_ms at all
        When metrics are calculated
        Then the skill records zero duration samples
        """
        metrics = calculate_skill_metrics(
            "abstract:never-timed",
            [
                {"outcome": "success", "qualitative_evaluation": None},
                {"outcome": "success", "qualitative_evaluation": None},
            ],
        )
        assert metrics.total_executions == 2
        assert metrics.duration_samples == 0

    @pytest.mark.unit
    def test_a_measured_fast_skill_still_records_its_samples(self) -> None:
        """Scenario: the skill was timed and was genuinely fast.
        Given entries carrying a real 90ms sample
        When metrics are calculated
        Then the sample is counted, so it stays distinguishable from silence
        """
        metrics = calculate_skill_metrics(
            "abstract:really-fast",
            [{"outcome": "success", "duration_ms": 90, "qualitative_evaluation": None}],
        )
        assert metrics.duration_samples == 1
        assert metrics.avg_duration_ms == 90

    @pytest.mark.unit
    def test_coverage_separates_untimed_skills_from_dispatch_bound_ones(self) -> None:
        """Scenario: one skill was never timed, another was timed and fast.
        Given both in one aggregation
        When the coverage section is rendered
        Then the untimed skill is reported as unrecorded, not as a fast average
        """
        result = _make_result(
            skills_analyzed=2,
            total_executions=3,
            dispatch_bound_skills=["abstract:really-fast"],
            untimed_skills=["abstract:never-timed"],
        )
        text = "\n".join(format_signal_coverage(result))
        assert "no duration recorded" in text
        assert "abstract:never-timed" not in text.split("no duration recorded")[0]


class TestRatedCoverageMatchesWhatTheDetectorsConsume:
    """An evaluation without a rating cannot feed a rating detector."""

    @pytest.mark.unit
    def test_an_evaluation_without_a_rating_is_not_counted_as_rated(self) -> None:
        """Scenario: an evaluation carries friction points but no rating.
        Given one such entry
        When metrics are calculated
        Then it does not count toward rated executions
        """
        metrics = calculate_skill_metrics(
            "abstract:eval-without-rating",
            [
                {
                    "outcome": "success",
                    "qualitative_evaluation": {"friction_points": ["x"]},
                }
            ],
        )
        assert metrics.avg_rating is None
        assert metrics.rated_executions == 0

    @pytest.mark.unit
    def test_an_evaluation_with_a_rating_is_counted(self) -> None:
        """Scenario: an evaluation carries a rating.
        Given one such entry
        When metrics are calculated
        Then it counts toward rated executions
        """
        metrics = calculate_skill_metrics(
            "abstract:eval-with-rating",
            [{"outcome": "success", "qualitative_evaluation": {"rating": 4.0}}],
        )
        assert metrics.rated_executions == 1


class TestSkillSummaryTableSeparatesAbsentSignalFromMeasurement:
    """The summary table must not restate the conflation the report removes.

    Signal Coverage reports which detectors received usable input. The
    Skill Performance Summary is the table a reader actually scans, and it
    rendered `avg_duration_ms` unconditionally: a skill with no duration
    sample printed `0.0s`, the same cell a genuinely instantaneous skill
    would print. The report therefore contradicted its own coverage
    section. The Rating column had the mirror defect, testing the value for
    truthiness rather than for presence, so a real rating of 0.0 displayed
    as `N/A` and read as missing signal.
    """

    @pytest.mark.unit
    def test_an_untimed_skill_does_not_render_as_zero_seconds(self) -> None:
        """Scenario: the logger never recorded a duration for this skill.
        Given metrics carrying no duration samples
        When the summary table is rendered
        Then the duration cell reports not-measured rather than 0.0s
        """
        metrics = {
            "p:never-timed": _make_metrics(
                skill="p:never-timed", avg_duration=0.0, duration_samples=0
            )
        }
        row = next(
            line for line in format_skill_summary(metrics) if "never-timed" in line
        )
        assert "0.0s" not in row
        assert "N/A" in row

    @pytest.mark.unit
    def test_a_measured_fast_skill_still_renders_its_duration(self) -> None:
        """Scenario: the skill was timed and was genuinely fast.
        Given metrics carrying a real 90ms sample
        When the summary table is rendered
        Then the measured duration is shown, not suppressed as absent
        """
        metrics = {
            "p:really-fast": _make_metrics(
                skill="p:really-fast", avg_duration=90.0, duration_samples=1
            )
        }
        row = next(
            line for line in format_skill_summary(metrics) if "really-fast" in line
        )
        assert "0.1s" in row

    @pytest.mark.unit
    def test_a_skill_measured_at_zero_still_renders_a_duration(self) -> None:
        """Scenario: a real sample happened to round to zero.
        Given metrics carrying a sample whose average is 0.0
        When the summary table is rendered
        Then the cell shows the measurement rather than claiming none exists
        """
        metrics = {
            "p:instant": _make_metrics(
                skill="p:instant", avg_duration=0.0, duration_samples=3
            )
        }
        row = next(line for line in format_skill_summary(metrics) if "instant" in line)
        assert "0.0s" in row

    @pytest.mark.unit
    def test_a_rating_of_zero_is_not_reported_as_absent(self) -> None:
        """Scenario: an evaluation carries a rating of exactly 0.0.
        Given metrics whose avg_rating is 0.0 rather than None
        When the summary table is rendered
        Then the rating is shown, because it was measured
        """
        metrics = {"p:zero-rated": _make_metrics(skill="p:zero-rated", avg_rating=0.0)}
        row = next(
            line for line in format_skill_summary(metrics) if "zero-rated" in line
        )
        assert "0.0/5.0" in row


class TestCoverageSeparatesUnrunInstrumentsFromWrongOnes:
    """Naming an absence is not enough. The report must say whether to act.

    Reported at #656 by the repository owner: a meta-learning system
    settles into local minima, so a section that only labels signal as
    missing lets a legitimate area of reflection be bypassed period after
    period. Both absences in this report currently read alike, yet only
    one of them is anyone's to close. Ratings are absent because a working
    instrument was not run, and `/evaluate-skill` closes that gap. Durations
    are absent because the measurement point brackets loading SKILL.md
    rather than the work, so no command closes it and the gap holds until
    the instrumentation moves. The first absence must not be carried
    forward as a standing condition. The second may be.
    """

    @pytest.mark.unit
    def test_absent_ratings_name_the_run_that_closes_the_gap(self) -> None:
        """Scenario: no execution carries an evaluation.
        Given a period with zero rated executions
        When the coverage section is rendered
        Then it states the instrument was not run and must not be carried forward
        """
        text = "\n".join(format_signal_coverage(_make_result(total_executions=101)))
        assert "was not run" in text
        assert "next period" in text

    @pytest.mark.unit
    def test_absent_durations_state_that_no_run_closes_the_gap(self) -> None:
        """Scenario: every timed skill is dispatch-bound.
        Given a period whose durations all fall under the dispatch floor
        When the coverage section is rendered
        Then it states no command closes this absence, so it may persist
        """
        text = "\n".join(
            format_signal_coverage(
                _make_result(skills_analyzed=2, dispatch_bound_skills=["p:a", "p:b"])
            )
        )
        assert "No command closes this one" in text

    @pytest.mark.unit
    def test_measured_ratings_carry_no_repair_instruction(self) -> None:
        """Scenario: the instrument was run and produced ratings.
        Given a period with rated executions
        When the coverage section is rendered
        Then no repair instruction appears, because there is no gap to close
        """
        text = "\n".join(
            format_signal_coverage(
                _make_result(total_executions=20, rated_executions=5)
            )
        )
        assert "was not run" not in text
        assert "next period" not in text


class TestCoverageOfAnEmptyPeriod:
    """A period with no executions has no coverage to describe.

    Rendering "0 of 0 executions carry a `qualitative_evaluation`" invites
    the reader to treat an empty log as a measured ratings shortfall. The
    report has no input at all, which is a different statement.
    """

    @pytest.mark.unit
    def test_an_empty_period_says_so_instead_of_counting_zero_of_zero(self) -> None:
        """Scenario: the period contains no executions whatsoever.
        Given an aggregation over zero executions
        When the coverage section is rendered
        Then it reports the absent input rather than a 0 of 0 ratio
        """
        text = "\n".join(
            format_signal_coverage(_make_result(skills_analyzed=0, total_executions=0))
        )
        assert "0 of 0" not in text
        assert "no executions were recorded" in text

    @pytest.mark.unit
    def test_an_empty_period_still_renders_the_section(self) -> None:
        """Scenario: the period contains no executions whatsoever.
        Given an aggregation over zero executions
        When the coverage section is rendered
        Then the section header and its closing rule are still emitted
        """
        lines = format_signal_coverage(
            _make_result(skills_analyzed=0, total_executions=0)
        )
        assert "## Signal Coverage" in lines
        assert lines[-2] == "---"


class TestImpossibleDurationsAreNotSamples:
    """A negative duration is a corrupt reading, not a fast one.

    Found by running #656's own unchecked manual test-plan item, which
    regenerates the report against this repository's real logs:
    `attune:mission-orchestrator` rendered an average of `-0.1s`, traced to
    a single stored sample of `-2375`. `duration_ms` is the interval
    between two hooks, so a mismatched or clock-adjusted pair can store an
    interval no execution could have taken. Averaging it in drags the mean
    below the dispatch floor and classifies the skill as averaging under
    250ms on the strength of a value that cannot be a measurement. The
    reading is discarded rather than clamped to zero, because clamping
    would assert the execution took no time, which invents a measurement
    where the PR's whole purpose is to stop doing that.
    """

    @pytest.mark.unit
    def test_a_negative_duration_is_not_counted_as_a_sample(self) -> None:
        """Scenario: the hook pair stored an impossible interval.
        Given a lone entry whose duration_ms is negative
        When metrics are calculated
        Then it contributes no sample, so the skill counts as untimed
        """
        metrics = calculate_skill_metrics(
            "abstract:clock-skewed",
            [{"outcome": "success", "duration_ms": -2375}],
        )
        assert metrics.duration_samples == 0
        assert metrics.avg_duration_ms == 0.0

    @pytest.mark.unit
    def test_a_negative_duration_does_not_drag_a_real_average(self) -> None:
        """Scenario: one corrupt reading sits among valid ones.
        Given two 100ms samples and one negative sample
        When metrics are calculated
        Then the average reflects only the two real samples
        """
        metrics = calculate_skill_metrics(
            "abstract:mostly-fine",
            [
                {"outcome": "success", "duration_ms": 100},
                {"outcome": "success", "duration_ms": -2375},
                {"outcome": "success", "duration_ms": 100},
            ],
        )
        assert metrics.duration_samples == 2
        assert metrics.avg_duration_ms == 100

    @pytest.mark.unit
    def test_a_zero_duration_remains_a_valid_sample(self) -> None:
        """Scenario: a genuine reading rounded to zero milliseconds.
        Given an entry whose duration_ms is exactly 0
        When metrics are calculated
        Then it still counts, because zero is possible and negative is not
        """
        metrics = calculate_skill_metrics(
            "abstract:instant",
            [{"outcome": "success", "duration_ms": 0}],
        )
        assert metrics.duration_samples == 1

    @pytest.mark.unit
    def test_max_duration_ignores_the_corrupt_reading(self) -> None:
        """Scenario: a corrupt reading sits alongside a real peak.
        Given one negative sample and one 500ms sample
        When metrics are calculated
        Then the maximum reports the real peak
        """
        metrics = calculate_skill_metrics(
            "abstract:peaky",
            [
                {"outcome": "success", "duration_ms": -2375},
                {"outcome": "success", "duration_ms": 500},
            ],
        )
        assert metrics.max_duration_ms == 500


class TestSuggestionOrder:
    """Improvement suggestions keep a stable order across runs."""

    def test_suggestions_are_unique_in_first_seen_order(self) -> None:
        """Scenario: duplicates drop out and the rest keep their log order.

        ``list(set(...))`` ordered them by string hash, which varies per
        process, so LEARNINGS.md reshuffled on every regeneration.
        """
        wanted = [f"suggestion {n:02d}" for n in range(12)]
        entries = [
            _make_entry(suggestions=wanted[:6]),
            _make_entry(suggestions=[wanted[0], *wanted[6:]]),
        ]

        metrics = calculate_skill_metrics("myplugin:my-skill", entries)

        assert metrics.improvement_suggestions == wanted
