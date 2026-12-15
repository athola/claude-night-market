"""Universal quota tracking for rate-limited services.

This is a generalized quota tracker that can be used by any plugin
integrating with rate-limited external services.

Usage:
    from leyline.quota_tracker import QuotaTracker

    tracker = QuotaTracker(service="my-service")
    status, warnings = tracker.get_quota_status()
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field

# ``timezone.utc`` (not ``datetime.UTC``) because this module is
# transitively imported by abstract's Python 3.9 hook tests via
# ``post_learnings_to_discussions`` -> ``leyline.git_platform`` ->
# ``leyline/__init__.py``. ``datetime.UTC`` is a 3.11+ alias and
# breaks the 3.9 import chain.
from datetime import datetime, timezone
from pathlib import Path

from leyline.atomic_file import file_lock, write_atomic
from leyline.plugin_data import claude_home
from leyline.tokens import estimate_file_tokens

# Quota threshold constants
CRITICAL_THRESHOLD = 95
WARNING_THRESHOLD = 80
SECONDS_PER_MINUTE = 60


@dataclass
class QuotaConfig:
    """Configuration for service quotas."""

    requests_per_minute: int = 60
    requests_per_day: int = 1000
    tokens_per_minute: int = 100000
    tokens_per_day: int = 1000000


@dataclass
class UsageStats:
    """Current usage statistics.

    ``__post_init__`` is the validation this type went without. It is
    constructed straight from parsed JSON as ``UsageStats(**data)``, which
    is a deserialization boundary and checked nothing: a counter arriving
    as a string constructed cleanly, the ``except TypeError`` around the
    call never fired, and the failure surfaced later at the ``+=`` inside
    the flock block, far from the file that caused it.
    """

    requests_this_minute: int = 0
    requests_today: int = 0
    tokens_this_minute: int = 0
    tokens_today: int = 0
    last_request_time: float = 0.0
    # Start of the current minute window. ``last_request_time`` cannot
    # define it: it moves on every request, so a steady stream with gaps
    # under 60 s would never close the window.
    minute_window_start: float = 0.0

    def __post_init__(self) -> None:
        """Coerce the counters to numbers, or reject the record."""
        for field_name in (
            "requests_this_minute",
            "requests_today",
            "tokens_this_minute",
            "tokens_today",
        ):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(
                    f"{field_name} must be an int, got {type(value).__name__}"
                )
            if value < 0:
                raise ValueError(f"{field_name} must not be negative, got {value}")
        for field_name in ("last_request_time", "minute_window_start"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(
                    f"{field_name} must be a number, got {type(value).__name__}"
                )
            setattr(self, field_name, float(value))


@dataclass
class QuotaStatus:
    """Quota status result."""

    level: str  # "healthy", "warning", "critical"
    warnings: list[str] = field(default_factory=list)
    usage_percent: dict[str, float] = field(default_factory=dict)


class QuotaTracker:
    """Universal quota tracker for rate-limited services."""

    def __init__(
        self,
        service: str,
        config: QuotaConfig | None = None,
        storage_dir: Path | None = None,
    ) -> None:
        self.service = service
        self.config = config or QuotaConfig()

        # Storage location
        if storage_dir:
            self.storage_dir = storage_dir
        else:
            self.storage_dir = claude_home() / "leyline" / "quota"

        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.usage_file = self.storage_dir / f"{service}_usage.json"

        self._load_usage()

    def _load_usage(self) -> None:
        """Load usage data from storage."""
        if self.usage_file.exists():
            try:
                data = json.loads(self.usage_file.read_text())
                # Files written before minute_window_start existed: the last
                # request is the closest record of when their window opened.
                if isinstance(data, dict):
                    data.setdefault(
                        "minute_window_start", data.get("last_request_time", 0.0)
                    )
                self.usage = UsageStats(**data)
            except (json.JSONDecodeError, TypeError, ValueError):
                # Reading a corrupt file as zero would report a healthy
                # quota and let the next write erase the history. Keep the
                # file for inspection and start a fresh count beside it.
                self._set_aside_corrupt()
                self.usage = UsageStats()
        else:
            self.usage = UsageStats()

        self._cleanup_old_data()

    def _set_aside_corrupt(self) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")  # noqa: UP017 - Python 3.9 import compat (see module docstring)
        backup = self.usage_file.with_name(f"{self.usage_file.name}.corrupt-{stamp}")
        try:
            os.replace(self.usage_file, backup)
        except FileNotFoundError:
            return  # another process already moved it aside
        sys.stderr.write(
            f"leyline quota: corrupt usage file {self.usage_file}; moved to {backup}\n"
        )

    def _save_usage(self) -> None:
        """Save usage data to storage."""
        data = {
            "requests_this_minute": self.usage.requests_this_minute,
            "requests_today": self.usage.requests_today,
            "tokens_this_minute": self.usage.tokens_this_minute,
            "tokens_today": self.usage.tokens_today,
            "last_request_time": self.usage.last_request_time,
            "minute_window_start": self.usage.minute_window_start,
        }
        # Readers take no lock: a truncate-then-write let one read an empty
        # file and report a zeroed, healthy quota.
        write_atomic(self.usage_file, json.dumps(data, indent=2), mode=None)

    def _cleanup_old_data(self) -> None:
        """Reset counters if time periods have passed."""
        now = time.time()

        # Reset minute counters once the current minute window has closed
        if now - self.usage.minute_window_start >= SECONDS_PER_MINUTE:
            self.usage.requests_this_minute = 0
            self.usage.tokens_this_minute = 0
            self.usage.minute_window_start = now

        # Reset daily counters if new day
        last_date = datetime.fromtimestamp(
            self.usage.last_request_time,
            tz=timezone.utc,  # noqa: UP017 - kept for Python 3.9 import compat (see module docstring)
        ).date()
        current_date = datetime.now(  # noqa: UP017 - kept for Python 3.9 import compat (see module docstring)
            timezone.utc,
        ).date()
        if current_date > last_date:
            self.usage.requests_today = 0
            self.usage.tokens_today = 0

    def record_request(
        self,
        tokens: int = 0,
        success: bool = True,
        duration: float = 0.0,
    ) -> None:
        """Record a request to the service.

        Hooks and CLIs share one usage file, so the read, the increment and
        the write happen under an exclusive lock. An in-memory count from
        construction time would overwrite whatever another process wrote
        since.
        """
        with file_lock(self.usage_file):
            self._load_usage()
            self.usage.requests_this_minute += 1
            self.usage.requests_today += 1
            self.usage.tokens_this_minute += tokens
            self.usage.tokens_today += tokens
            self.usage.last_request_time = time.time()
            self._save_usage()

    def get_current_usage(self) -> UsageStats:
        """Get current usage statistics, as every writer has left them."""
        self._load_usage()
        return self.usage

    def get_quota_status(self) -> tuple[str, list[str]]:
        """Get current quota status.

        Returns:
            Tuple of (status_level, list of warnings)
            Status levels: "healthy", "warning", "critical"

        """
        self._load_usage()
        warnings = []

        # Calculate usage percentages (guard against zero config limits)
        rpm_percent = (
            (self.usage.requests_this_minute / self.config.requests_per_minute) * 100
            if self.config.requests_per_minute > 0
            else 100.0
        )
        daily_percent = (
            (self.usage.requests_today / self.config.requests_per_day) * 100
            if self.config.requests_per_day > 0
            else 100.0
        )
        tpm_percent = (
            (self.usage.tokens_this_minute / self.config.tokens_per_minute) * 100
            if self.config.tokens_per_minute > 0
            else 100.0
        )
        daily_tokens_percent = (
            (self.usage.tokens_today / self.config.tokens_per_day) * 100
            if self.config.tokens_per_day > 0
            else 100.0
        )

        # Determine status level
        max_usage = max(rpm_percent, daily_percent, tpm_percent, daily_tokens_percent)

        if max_usage >= CRITICAL_THRESHOLD:
            level = "critical"
        elif max_usage >= WARNING_THRESHOLD:
            level = "warning"
        else:
            level = "healthy"

        # Generate warnings
        if rpm_percent >= WARNING_THRESHOLD:
            warnings.append(
                f"RPM at {rpm_percent:.1f}% "
                f"({self.usage.requests_this_minute}/{self.config.requests_per_minute})",
            )
        if daily_percent >= WARNING_THRESHOLD:
            warnings.append(
                f"Daily requests at {daily_percent:.1f}% "
                f"({self.usage.requests_today}/{self.config.requests_per_day})",
            )
        if tpm_percent >= WARNING_THRESHOLD:
            warnings.append(
                f"TPM at {tpm_percent:.1f}% "
                f"({self.usage.tokens_this_minute}/{self.config.tokens_per_minute})",
            )
        if daily_tokens_percent >= WARNING_THRESHOLD:
            warnings.append(
                f"Daily tokens at {daily_tokens_percent:.1f}% "
                f"({self.usage.tokens_today}/{self.config.tokens_per_day})",
            )

        return level, warnings

    def can_handle_task(self, estimated_tokens: int) -> tuple[bool, list[str]]:
        """Check if quota can handle a task.

        Returns:
            Tuple of (can_proceed, list of issues)

        """
        self._load_usage()
        issues = []

        # Check if tokens would exceed limits
        if (
            self.usage.tokens_this_minute + estimated_tokens
            > self.config.tokens_per_minute
        ):
            exceeded_tpm = self.usage.tokens_this_minute + estimated_tokens
            issues.append(
                f"Would exceed TPM limit "
                f"({exceeded_tpm} > {self.config.tokens_per_minute})",
            )

        if self.usage.tokens_today + estimated_tokens > self.config.tokens_per_day:
            exceeded_daily = self.usage.tokens_today + estimated_tokens
            issues.append(
                f"Would exceed daily token limit "
                f"({exceeded_daily} > {self.config.tokens_per_day})",
            )

        # Check request counts
        if self.usage.requests_this_minute >= self.config.requests_per_minute:
            issues.append("RPM limit reached")

        if self.usage.requests_today >= self.config.requests_per_day:
            issues.append("Daily request limit reached")

        return len(issues) == 0, issues

    def estimate_file_tokens(self, path: Path) -> int:
        """Delegate to ``leyline.tokens`` so both estimators return one count."""
        return estimate_file_tokens(path)

    def estimate_task_tokens(
        self,
        file_paths: list[str | Path],
        prompt_length: int = 100,
    ) -> int:
        """Estimate total tokens for a task."""
        total = prompt_length // 4  # Rough prompt token estimate

        for path_input in file_paths:
            path = Path(path_input) if isinstance(path_input, str) else path_input
            total += self.estimate_file_tokens(path)

        return total


def main() -> None:
    """CLI interface for quota tracker."""
    parser = argparse.ArgumentParser(description="Check service quota status")
    parser.add_argument("service", help="Service name")
    parser.add_argument("--check", action="store_true", help="Check quota status")
    parser.add_argument("--estimate", nargs="+", help="Estimate tokens for files")

    args = parser.parse_args()

    tracker = QuotaTracker(service=args.service)

    if args.check:
        level, warnings = tracker.get_quota_status()
        print(f"Status: {level}")
        for w in warnings:
            print(f"  Warning: {w}")
    elif args.estimate:
        total = tracker.estimate_task_tokens(args.estimate)
        can_proceed, issues = tracker.can_handle_task(total)
        print(f"Estimated tokens: {total}")
        if can_proceed:
            print("OK: quota available")
        else:
            for issue in issues:
                print(f"  Issue: {issue}")


if __name__ == "__main__":
    main()
