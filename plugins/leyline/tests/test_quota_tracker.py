"""Tests for quota tracking utilities."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from leyline import quota_tracker
from leyline import tokens as leyline_tokens
from leyline.quota_tracker import QuotaConfig, QuotaTracker, UsageStats


@pytest.mark.unit
class TestQuotaTracker:
    """Feature: Quota tracking for rate-limited services."""

    @pytest.mark.bdd
    def test_quota_status_warns_on_high_token_usage(self, tmp_path: Path) -> None:
        """Scenario: High token usage triggers warning level."""
        config = QuotaConfig(tokens_per_minute=100, requests_per_minute=60)
        tracker = QuotaTracker(
            service="test-service",
            config=config,
            storage_dir=tmp_path,
        )

        tracker.record_request(tokens=90)

        level, warnings = tracker.get_quota_status()

        assert level == "warning"
        assert any("TPM" in warning for warning in warnings)

    @pytest.mark.bdd
    def test_can_handle_task_flags_token_overage(self, tmp_path: Path) -> None:
        """Scenario: Task exceeds minute token budget."""
        config = QuotaConfig(tokens_per_minute=100, requests_per_minute=60)
        tracker = QuotaTracker(
            service="test-service",
            config=config,
            storage_dir=tmp_path,
        )

        tracker.record_request(tokens=90)

        can_proceed, issues = tracker.can_handle_task(20)

        assert can_proceed is False
        assert any("TPM limit" in issue for issue in issues)

    @pytest.mark.bdd
    def test_estimate_task_tokens_accounts_for_prompt(self, tmp_path: Path) -> None:
        """Scenario: Estimating tokens from prompt and file sizes."""
        file_path = tmp_path / "notes.txt"
        file_path.write_text("a" * 40)

        tracker = QuotaTracker(service="test-service", storage_dir=tmp_path)

        expected = 100 // 4
        expected += tracker.estimate_file_tokens(file_path)

        assert tracker.estimate_task_tokens([file_path], prompt_length=100) == expected

    @pytest.mark.bdd
    def test_quota_status_healthy_when_usage_low(self, tmp_path: Path) -> None:
        """Scenario: Low usage results in healthy status.

        Given low request and token usage
        When checking quota status
        Then it should return healthy level with no warnings.
        """
        config = QuotaConfig(
            tokens_per_minute=1000,
            requests_per_minute=60,
            requests_per_day=1000,
        )
        tracker = QuotaTracker(
            service="test-healthy",
            config=config,
            storage_dir=tmp_path,
        )

        tracker.record_request(tokens=10)

        level, warnings = tracker.get_quota_status()

        assert level == "healthy"
        assert len(warnings) == 0

    @pytest.mark.bdd
    def test_quota_status_critical_at_high_usage(self, tmp_path: Path) -> None:
        """Scenario: Very high usage triggers critical status.

        Given usage above 95% threshold
        When checking quota status
        Then it should return critical level.
        """
        config = QuotaConfig(tokens_per_minute=100, requests_per_minute=10)
        tracker = QuotaTracker(
            service="test-critical",
            config=config,
            storage_dir=tmp_path,
        )

        # Record enough to exceed 95%
        tracker.record_request(tokens=96)

        level, warnings = tracker.get_quota_status()

        assert level == "critical"

    @pytest.mark.bdd
    def test_quota_status_warns_on_high_rpm(self, tmp_path: Path) -> None:
        """Scenario: High RPM usage triggers warning.

        Given requests per minute above 80%
        When checking quota status
        Then it should include RPM warning.
        """
        config = QuotaConfig(requests_per_minute=10, tokens_per_minute=10000)
        tracker = QuotaTracker(
            service="test-rpm",
            config=config,
            storage_dir=tmp_path,
        )

        # Record 9 requests to hit 90% RPM
        for _ in range(9):
            tracker.record_request(tokens=1)

        level, warnings = tracker.get_quota_status()

        assert level in ("warning", "critical")
        assert any("RPM" in w for w in warnings)

    @pytest.mark.bdd
    def test_quota_status_warns_on_high_daily_requests(self, tmp_path: Path) -> None:
        """Scenario: High daily request count triggers warning.

        Given daily requests above 80%
        When checking quota status
        Then it should include daily request warning.
        """
        config = QuotaConfig(
            requests_per_day=10,
            requests_per_minute=1000,
            tokens_per_minute=100000,
        )
        tracker = QuotaTracker(
            service="test-daily",
            config=config,
            storage_dir=tmp_path,
        )

        # Manually set daily usage high (with recent timestamp to avoid cleanup)
        tracker.usage.requests_today = 9
        tracker.usage.last_request_time = time.time()
        tracker._save_usage()

        level, warnings = tracker.get_quota_status()

        assert any("Daily" in w for w in warnings)

    @pytest.mark.bdd
    def test_can_handle_task_flags_daily_token_overage(self, tmp_path: Path) -> None:
        """Scenario: Task would exceed daily token limit.

        Given high daily token usage
        When checking if task can be handled
        Then it should flag daily limit exceeded.
        """
        config = QuotaConfig(tokens_per_day=100, tokens_per_minute=10000)
        tracker = QuotaTracker(
            service="test-daily-tokens",
            config=config,
            storage_dir=tmp_path,
        )

        # Set high usage with recent timestamp to avoid cleanup
        tracker.usage.tokens_today = 90
        tracker.usage.last_request_time = time.time()
        tracker._save_usage()

        can_proceed, issues = tracker.can_handle_task(20)

        assert can_proceed is False
        assert any("daily token limit" in issue for issue in issues)

    @pytest.mark.bdd
    def test_can_handle_task_flags_rpm_limit_reached(self, tmp_path: Path) -> None:
        """Scenario: RPM limit already reached.

        Given requests this minute at limit
        When checking if task can be handled
        Then it should flag RPM limit.
        """
        config = QuotaConfig(requests_per_minute=5)
        tracker = QuotaTracker(
            service="test-rpm-limit",
            config=config,
            storage_dir=tmp_path,
        )

        # Set limit reached with recent timestamp to avoid cleanup
        tracker.usage.requests_this_minute = 5
        tracker.usage.last_request_time = time.time()
        tracker._save_usage()

        can_proceed, issues = tracker.can_handle_task(10)

        assert can_proceed is False
        assert any("RPM limit" in issue for issue in issues)

    @pytest.mark.bdd
    def test_can_handle_task_flags_daily_request_limit(self, tmp_path: Path) -> None:
        """Scenario: Daily request limit reached.

        Given daily requests at limit
        When checking if task can be handled
        Then it should flag daily request limit.
        """
        config = QuotaConfig(requests_per_day=10)
        tracker = QuotaTracker(
            service="test-daily-limit",
            config=config,
            storage_dir=tmp_path,
        )

        # Set limit reached with recent timestamp to avoid cleanup
        tracker.usage.requests_today = 10
        tracker.usage.last_request_time = time.time()
        tracker._save_usage()

        can_proceed, issues = tracker.can_handle_task(10)

        assert can_proceed is False
        assert any("Daily request limit" in issue for issue in issues)

    @pytest.mark.bdd
    def test_get_current_usage_returns_stats(self, tmp_path: Path) -> None:
        """Scenario: Getting current usage after recording requests.

        Given recorded requests
        When getting current usage
        Then it should return accurate statistics.
        """
        tracker = QuotaTracker(service="test-usage", storage_dir=tmp_path)

        tracker.record_request(tokens=50)
        tracker.record_request(tokens=30)

        usage = tracker.get_current_usage()

        assert usage.requests_this_minute == 2
        assert usage.tokens_this_minute == 80

    @pytest.mark.bdd
    def test_estimate_file_tokens_nonexistent_file(self, tmp_path: Path) -> None:
        """Scenario: Estimating tokens for non-existent file.

        Given a file path that doesn't exist
        When estimating file tokens
        Then it should return 0.
        """
        tracker = QuotaTracker(service="test-estimate", storage_dir=tmp_path)

        result = tracker.estimate_file_tokens(tmp_path / "nonexistent.py")

        assert result == 0

    @pytest.mark.bdd
    @pytest.mark.parametrize("suffix", [".py", ".md", ".go", ".unknown"])
    def test_estimate_file_tokens_matches_leyline_tokens(
        self, tmp_path: Path, suffix: str
    ) -> None:
        """Scenario: Both file estimators agree, overhead included."""
        file_path = tmp_path / f"sample{suffix}"
        file_path.write_text("a" * 3200)
        tracker = QuotaTracker(service="test-parity", storage_dir=tmp_path)

        assert tracker.estimate_file_tokens(file_path) == (
            leyline_tokens.estimate_file_tokens(file_path)
        )


@pytest.mark.unit
class TestQuotaTrackerStorage:
    """Feature: Quota tracker storage and persistence."""

    @pytest.mark.bdd
    def test_load_usage_handles_corrupt_json(self, tmp_path: Path) -> None:
        """Scenario: Loading corrupt usage file falls back to empty stats.

        Given a corrupt JSON usage file
        When creating tracker
        Then it should initialize with empty stats.
        """
        usage_file = tmp_path / "corrupt-service_usage.json"
        usage_file.write_text("not valid json {{{")

        tracker = QuotaTracker(service="corrupt-service", storage_dir=tmp_path)

        assert tracker.usage.requests_this_minute == 0
        assert tracker.usage.tokens_today == 0

    @pytest.mark.bdd
    def test_load_usage_handles_invalid_data_types(self, tmp_path: Path) -> None:
        """Scenario: Loading usage file with wrong types falls back to empty.

        Given a JSON file with invalid data types
        When creating tracker
        Then it should initialize with empty stats.
        """
        usage_file = tmp_path / "badtypes-service_usage.json"
        usage_file.write_text('{"requests_this_minute": "not-a-number"}')

        tracker = QuotaTracker(service="badtypes-service", storage_dir=tmp_path)

        assert tracker.usage.requests_this_minute == 0

    @pytest.mark.bdd
    def test_load_usage_from_existing_file(self, tmp_path: Path) -> None:
        """Scenario: Loading valid usage file restores stats.

        Given a valid usage JSON file
        When creating tracker
        Then it should restore the saved statistics.
        """
        usage_file = tmp_path / "existing-service_usage.json"
        usage_file.write_text(
            f'{{"requests_this_minute": 5, "requests_today": 10, '
            f'"tokens_this_minute": 100, "tokens_today": 500, '
            f'"last_request_time": {time.time()}}}'
        )

        tracker = QuotaTracker(service="existing-service", storage_dir=tmp_path)

        assert tracker.usage.requests_this_minute == 5
        assert tracker.usage.requests_today == 10


@pytest.mark.unit
class TestQuotaTrackerCLI:
    """Feature: Quota tracker CLI interface."""

    @pytest.mark.bdd
    def test_main_check_mode(
        self, tmp_path: Path, monkeypatch, capsys: pytest.CaptureFixture
    ) -> None:
        """Scenario: CLI check mode prints the quota status level.

        Given CLI invoked with --check flag
        When running main
        Then stdout names the status level it read.
        """
        monkeypatch.setattr("sys.argv", ["quota_tracker", "test-cli", "--check"])
        # Override storage to use tmp_path
        original_init = QuotaTracker.__init__

        def patched_init(self, service, config=None, storage_dir=None):
            original_init(self, service, config, storage_dir=tmp_path)

        monkeypatch.setattr(QuotaTracker, "__init__", patched_init)

        quota_tracker.main()

        assert "Status:" in capsys.readouterr().out

    @pytest.mark.bdd
    def test_main_estimate_mode(
        self, tmp_path: Path, monkeypatch, capsys: pytest.CaptureFixture
    ) -> None:
        """Scenario: CLI estimate mode reports a token count and clears.

        Given CLI invoked with --estimate and a file inside the budget
        When running main
        Then stdout carries a non-zero estimate and the all-clear line.
        """
        test_file = tmp_path / "sample.py"
        test_file.write_text("print('hello')")

        monkeypatch.setattr(
            "sys.argv",
            ["quota_tracker", "test-estimate-cli", "--estimate", str(test_file)],
        )

        original_init = QuotaTracker.__init__

        def patched_init(self, service, config=None, storage_dir=None):
            original_init(self, service, config, storage_dir=tmp_path)

        monkeypatch.setattr(QuotaTracker, "__init__", patched_init)

        quota_tracker.main()

        out = capsys.readouterr().out
        estimate_line = next(
            line for line in out.splitlines() if line.startswith("Estimated tokens:")
        )
        assert int(estimate_line.split(":")[1]) > 0
        assert "OK: quota available" in out

    @pytest.mark.bdd
    def test_main_estimate_with_issues(
        self, tmp_path: Path, monkeypatch, capsys: pytest.CaptureFixture
    ) -> None:
        """Scenario: CLI estimate names the issues when quota is exceeded.

        Given CLI invoked with --estimate against a 10-token budget
        When running main
        Then stdout lists at least one issue and withholds the all-clear.
        """
        test_file = tmp_path / "large.py"
        test_file.write_text("x" * 10000)

        monkeypatch.setattr(
            "sys.argv",
            ["quota_tracker", "test-issues-cli", "--estimate", str(test_file)],
        )

        # Create tracker with very low limits
        original_init = QuotaTracker.__init__

        def patched_init(self, service, config=None, storage_dir=None):
            low_config = QuotaConfig(tokens_per_minute=10, tokens_per_day=10)
            original_init(self, service, config=low_config, storage_dir=tmp_path)

        monkeypatch.setattr(QuotaTracker, "__init__", patched_init)

        quota_tracker.main()

        out = capsys.readouterr().out
        assert "  Issue:" in out
        assert "OK: quota available" not in out


class TestConcurrentRecording:
    """Two trackers on one usage file must not lose each other's requests.

    record_request() read the file at construction, incremented in memory
    and wrote the whole file back, so two callers in flight lost one
    increment each time. Hooks and CLIs share the same file.
    """

    def test_two_trackers_on_one_file_both_count(self, tmp_path: Path) -> None:
        """Each record_request lands in the file the other tracker reads."""
        first = QuotaTracker("svc", storage_dir=tmp_path)
        second = QuotaTracker("svc", storage_dir=tmp_path)
        first.record_request(tokens=10)
        second.record_request(tokens=5)
        fresh = QuotaTracker("svc", storage_dir=tmp_path)
        assert fresh.usage.requests_today == 2
        assert fresh.usage.tokens_today == 15


class TestUsageStatsValidatesItsInput:
    """``UsageStats(**data)`` is a deserialization boundary.

    It validated nothing, so a counter arriving from JSON as a string
    constructed cleanly, the ``except TypeError`` around the call never
    fired, and the failure landed later at the ``+=`` inside the flock
    block, far from the file that caused it.
    """

    def test_a_string_counter_is_rejected(self) -> None:
        """A counter that is not an int must not construct."""
        with pytest.raises(TypeError):
            UsageStats(requests_today="12")

    def test_a_negative_counter_is_rejected(self) -> None:
        """A negative usage count is not a state this type can hold."""
        with pytest.raises(ValueError):
            UsageStats(tokens_today=-1)

    @pytest.mark.parametrize("field_name", ["last_request_time", "minute_window_start"])
    def test_a_non_numeric_timestamp_is_rejected(self, field_name: str) -> None:
        """A timestamp that is not a number must not construct.

        GIVEN a window timestamp that arrived from JSON as a string
        WHEN UsageStats is built from it
        THEN a TypeError names the field and the offending type.
        """
        with pytest.raises(TypeError, match=f"{field_name} must be a number, got str"):
            UsageStats(**{field_name: "yesterday"})

    def test_a_boolean_timestamp_is_rejected(self) -> None:
        """A bool passes isinstance(int) but is not a timestamp.

        GIVEN last_request_time set to True
        WHEN UsageStats is built from it
        THEN a TypeError names bool.
        """
        with pytest.raises(TypeError, match="got bool"):
            UsageStats(last_request_time=True)

    def test_a_corrupt_usage_file_falls_back_to_a_fresh_record(
        self, tmp_path: Path
    ) -> None:
        """The loader recovers instead of failing later at the increment."""
        tracker = QuotaTracker(service="test", storage_dir=tmp_path)
        tracker.usage_file.write_text(
            json.dumps({"requests_today": "many", "tokens_today": 0}),
            encoding="utf-8",
        )
        tracker._load_usage()
        assert tracker.usage.requests_today == 0

    def test_a_valid_record_still_loads(self, tmp_path: Path) -> None:
        """Validation must not cost the loader its normal path.

        The timestamp is current because ``_load_usage`` runs
        ``_cleanup_old_data`` straight after, which correctly zeroes
        counters carried over from an earlier day.
        """
        tracker = QuotaTracker(service="test", storage_dir=tmp_path)
        tracker.usage_file.write_text(
            json.dumps({"requests_today": 5, "last_request_time": time.time()}),
            encoding="utf-8",
        )
        tracker._load_usage()
        assert tracker.usage.requests_today == 5


@pytest.mark.unit
class TestMinuteWindowAndDailyTokens:
    """The counters measure what they name."""

    def test_steady_requests_below_rpm_never_reach_the_rpm_limit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """One request every 50 s is 1.2 per minute and must not hit 60 RPM.

        ``last_request_time`` is refreshed on every request, so a window
        measured from it never closes while gaps stay under 60 s.
        """
        start = 1_760_000_000.0
        clock = [start]
        monkeypatch.setattr(quota_tracker.time, "time", lambda: clock[0])
        tracker = QuotaTracker("svc", QuotaConfig(), storage_dir=tmp_path)

        for index in range(60):
            clock[0] = start + index * 50
            tracker.record_request(tokens=10)
        tracker._load_usage()

        assert tracker.usage.requests_this_minute <= 2
        assert tracker.usage.tokens_this_minute <= 20
        assert tracker.can_handle_task(0) == (True, [])

    def test_requests_inside_one_minute_still_accumulate(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Ten requests 5 s apart all land in the same minute window."""
        start = 1_760_000_000.0
        clock = [start]
        monkeypatch.setattr(quota_tracker.time, "time", lambda: clock[0])
        tracker = QuotaTracker("svc", QuotaConfig(), storage_dir=tmp_path)

        for index in range(10):
            clock[0] = start + index * 5
            tracker.record_request(tokens=1)
        tracker._load_usage()

        assert tracker.usage.requests_this_minute == 10
        assert tracker.usage.tokens_this_minute == 10

    def test_exhausted_daily_tokens_report_critical(self, tmp_path: Path) -> None:
        """At 100% of tokens_per_day the status agrees with can_handle_task."""
        tracker = QuotaTracker("svc", QuotaConfig(), storage_dir=tmp_path)
        tracker.usage.tokens_today = tracker.config.tokens_per_day
        tracker.usage.last_request_time = time.time()
        tracker._save_usage()

        level, warnings = tracker.get_quota_status()

        assert level == "critical"
        assert any("Daily tokens" in warning for warning in warnings)
        assert tracker.can_handle_task(1)[0] is False


class TestAClosedMinuteWindowStopsCounting:
    """A tracker kept alive past its window must not refuse new work."""

    @staticmethod
    def _full_minute(tmp_path: Path) -> QuotaTracker:
        config = QuotaConfig(requests_per_minute=2, tokens_per_minute=1_000)
        tracker = QuotaTracker(service="window", config=config, storage_dir=tmp_path)
        tracker.record_request(tokens=1)
        tracker.record_request(tokens=1)
        tracker.usage.minute_window_start -= 61
        tracker._save_usage()
        return tracker

    def test_can_handle_task_after_the_window_closed(self, tmp_path: Path) -> None:
        """Two requests a minute ago leave this minute's budget untouched."""
        tracker = self._full_minute(tmp_path)

        assert tracker.can_handle_task(10) == (True, [])

    def test_quota_status_after_the_window_closed(self, tmp_path: Path) -> None:
        """The old minute's usage no longer reads as critical."""
        tracker = self._full_minute(tmp_path)

        assert tracker.get_quota_status() == ("healthy", [])


def test_usage_file_is_replaced_atomically(tmp_path: Path, monkeypatch) -> None:
    """Readers take no lock, so a truncating write let them read an empty file."""
    tracker = QuotaTracker(service="svc", storage_dir=tmp_path)
    replaced: list[str] = []
    real_replace = os.replace

    def spy(src, dst):
        replaced.append(Path(dst).name)
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    tracker.record_request(tokens=1)
    assert tracker.usage_file.name in replaced


class TestSharedUsageFile:
    """Hooks and CLIs share one usage file, so every read sees every writer."""

    @pytest.mark.unit
    def test_status_counts_requests_recorded_by_another_process(
        self, tmp_path: Path
    ) -> None:
        config = QuotaConfig(requests_per_minute=10)
        reader = QuotaTracker(service="s", config=config, storage_dir=tmp_path)
        writer = QuotaTracker(service="s", config=config, storage_dir=tmp_path)
        for _ in range(9):
            writer.record_request()

        level, _ = reader.get_quota_status()
        can_proceed, _ = reader.can_handle_task(0)

        assert level == "warning"
        assert reader.get_current_usage().requests_this_minute == 9
        assert can_proceed is True

    @pytest.mark.unit
    def test_a_corrupt_usage_file_is_set_aside_not_zeroed(
        self, tmp_path: Path, capsys
    ) -> None:
        usage_file = tmp_path / "s_usage.json"
        usage_file.write_text('{"requests_today": "x"')

        QuotaTracker(service="s", storage_dir=tmp_path)

        assert not usage_file.exists()
        backups = list(tmp_path.glob("s_usage.json.corrupt-*"))
        assert len(backups) == 1
        assert backups[0].read_text() == '{"requests_today": "x"'
        assert "corrupt" in capsys.readouterr().err

    @pytest.mark.unit
    def test_leyline_imports_without_fcntl(self) -> None:
        """quota_tracker and decision_journal lock through atomic_file, which
        has a Windows branch; a bare `import fcntl` broke `import leyline`.
        """
        code = (
            "import sys; sys.modules['fcntl'] = None; "
            "import leyline, leyline.quota_tracker, leyline.decision_journal"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=False,
            env={
                **os.environ,
                "PYTHONPATH": str(Path(quota_tracker.__file__).parents[1]),
            },
        )
        assert result.returncode == 0, result.stderr
