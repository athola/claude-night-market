"""Session-aware usage logging for audit trails and analytics.

This is a generalized usage logger that can be used by any plugin
for tracking operations, costs, and building analytics.

Usage:
    from leyline.usage_logger import UsageEvent, UsageLogger

    logger = UsageLogger(service="my-service")
    logger.log_usage(UsageEvent("operation", tokens=1000, success=True, duration=2.5))

Query from a shell with ``python -m leyline.usage_logger <service> --summary``.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from leyline.atomic_file import read_json_object, write_atomic
from leyline.plugin_data import claude_home

_log = logging.getLogger(__name__)


@dataclass
class LogEntry:
    """A single usage log entry."""

    timestamp: str
    session_id: str
    service: str
    operation: str
    tokens: int
    success: bool
    duration_seconds: float
    error_type: str | None = None
    error_message: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class UsageEvent:
    """Call-time fields for a single ``log_usage`` invocation.

    Session and service context are supplied by the logger. This carries
    only the per-operation data.
    """

    operation: str
    tokens: int = 0
    success: bool = True
    duration: float = 0.0
    error_type: str | None = None
    error_message: str | None = None
    metadata: dict[str, Any] | None = None


class UsageLogger:
    """Session-aware usage logger with JSONL storage."""

    SESSION_TIMEOUT = 3600  # 1 hour

    def __init__(
        self,
        service: str,
        storage_dir: Path | None = None,
        session_id: str | None = None,
    ) -> None:
        self.service = service

        # Storage location
        if storage_dir:
            self.storage_dir = storage_dir
        else:
            self.storage_dir = claude_home() / "leyline" / "usage"

        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.log_file = self.storage_dir / f"{service}.jsonl"
        self.session_file = self.storage_dir / f"{service}_session.json"

        # Session management
        if session_id:
            self.session_id = session_id
        else:
            self.session_id = self._get_or_create_session()

    def _read_session(self) -> dict[str, Any] | None:
        """Return the session file's object when it has a resumable shape.

        That is a non-empty string ``session_id`` and a non-bool numeric
        ``last_activity``. ``"session_id": null`` otherwise resumed as the
        session ``'None'``, and both readers must apply the same rule.
        """
        session = read_json_object(self.session_file, {})
        session_id = session.get("session_id")
        last_activity = session.get("last_activity")
        if (
            isinstance(session_id, str)
            and session_id
            and isinstance(last_activity, (int, float))
            and not isinstance(last_activity, bool)
        ):
            return session
        return None

    def _get_or_create_session(self) -> str:
        """Get existing session or create new one."""
        session = self._read_session()
        if (
            session is not None
            and time.time() - session["last_activity"] < self.SESSION_TIMEOUT
        ):
            return str(session["session_id"])
        if self.session_file.exists() and session is None:
            _log.warning("Session file unreadable, resetting: %s", self.session_file)

        # Create new session
        session_id = f"session_{int(time.time())}"
        self._save_session(session_id)
        return session_id

    def _save_session(self, session_id: str) -> None:
        """Start ``session_id`` afresh: ``created_at`` and ``last_activity`` are now.

        Overwrites the session file. Calling it on a live session resets
        its creation time.
        """
        session = {
            "session_id": session_id,
            "created_at": time.time(),
            "last_activity": time.time(),
        }
        write_atomic(self.session_file, json.dumps(session))

    def _update_session_activity(self) -> None:
        """Update session last activity timestamp."""
        session = self._read_session()
        if session is None:
            if self.session_file.exists():
                _log.warning(
                    "Session file corrupt during activity update: %s",
                    self.session_file,
                )
            return
        session["last_activity"] = time.time()
        write_atomic(self.session_file, json.dumps(session))

    def log_usage(self, event: UsageEvent) -> None:
        """Append ``event`` to ``<service>.jsonl`` and mark the session active.

        The entry is stamped with the current UTC time and this logger's
        session id. Refreshing ``last_activity`` keeps the session from
        timing out while it is in use.
        """
        entry = LogEntry(
            timestamp=datetime.utcnow().isoformat() + "Z",
            session_id=self.session_id,
            service=self.service,
            operation=event.operation,
            tokens=event.tokens,
            success=event.success,
            duration_seconds=event.duration,
            error_type=event.error_type,
            error_message=event.error_message,
            metadata=event.metadata or {},
        )

        # Append to JSONL file
        with open(self.log_file, "a") as f:
            f.write(json.dumps(entry.__dict__) + "\n")

        self._update_session_activity()

    def get_recent_operations(self, hours: int = 24) -> list[dict[str, Any]]:
        """Get operations from the last N hours."""
        if not self.log_file.exists():
            return []

        cutoff = datetime.utcnow() - timedelta(hours=hours)
        operations = []

        for line in self.log_file.read_text().splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                entry_time = datetime.fromisoformat(entry["timestamp"].rstrip("Z"))
                if entry_time >= cutoff:
                    operations.append(entry)
            except (json.JSONDecodeError, KeyError, ValueError):
                continue

        return operations

    def get_usage_summary(self, days: int = 7) -> dict[str, Any]:
        """Get usage summary for the last N days."""
        operations = self.get_recent_operations(hours=days * 24)

        if not operations:
            return {
                "total_operations": 0,
                "total_tokens": 0,
                "success_rate": 0.0,
                "total_duration": 0.0,
                "estimated_cost": 0.0,
            }

        total_tokens = sum(op.get("tokens", 0) for op in operations)
        successful = sum(1 for op in operations if op.get("success", False))
        total_duration = sum(op.get("duration_seconds", 0) for op in operations)

        return {
            "total_operations": len(operations),
            "total_tokens": total_tokens,
            "success_rate": successful / len(operations) if operations else 0.0,
            "total_duration": total_duration,
            # No per-service rate is recorded, and one flat rate across
            # every service invents a dollar figure. Unknown says so.
            "estimated_cost": None,
        }

    def get_recent_errors(self, count: int = 10) -> list[dict[str, Any]]:
        """Return up to ``count`` failed entries, newest first.

        An entry counts as an error only when its ``success`` field is
        ``False``. An entry with no ``success`` field is not one.
        """
        if not self.log_file.exists():
            return []

        errors = []
        for line in reversed(self.log_file.read_text().splitlines()):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                if not entry.get("success", True):
                    errors.append(entry)
                    if len(errors) >= count:
                        break
            except json.JSONDecodeError:
                continue

        return errors

    def get_session_operations(
        self, session_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Return every entry logged under ``session_id``, oldest first.

        ``None`` means this logger's current session.
        """
        target_session = session_id or self.session_id

        if not self.log_file.exists():
            return []

        operations = []
        for line in self.log_file.read_text().splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                if entry.get("session_id") == target_session:
                    operations.append(entry)
            except json.JSONDecodeError:
                continue

        return operations


def main() -> None:
    """CLI interface for usage logger."""
    parser = argparse.ArgumentParser(description="Query usage logs")
    parser.add_argument("service", help="Service name")
    parser.add_argument("--summary", action="store_true", help="Show usage summary")
    parser.add_argument("--recent", type=int, default=24, help="Hours of recent data")
    parser.add_argument("--errors", type=int, help="Show N recent errors")
    parser.add_argument(
        "--log",
        nargs=4,
        metavar=("OPERATION", "TOKENS", "SUCCESS", "DURATION"),
        help="Log an operation",
    )

    args = parser.parse_args()

    logger = UsageLogger(service=args.service)

    if args.summary:
        summary = logger.get_usage_summary()
        print(f"Usage Summary ({args.service}):")
        print(f"  Operations: {summary['total_operations']}")
        print(f"  Total tokens: {summary['total_tokens']:,}")
        print(f"  Success rate: {summary['success_rate']:.1%}")
        print(f"  Total duration: {summary['total_duration']:.1f}s")
        cost = summary["estimated_cost"]
        cost_text = "unknown" if cost is None else f"${cost:.4f}"
        print(f"  Estimated cost: {cost_text}")
    elif args.errors:
        errors = logger.get_recent_errors(args.errors)
        print(f"Recent Errors ({len(errors)}):")
        for err in errors:
            print(
                f"  [{err['timestamp']}] {err.get('error_type', 'Unknown')}: "
                f"{err.get('error_message', 'No message')}"
            )
    elif args.log:
        operation, tokens, success, duration = args.log
        logger.log_usage(
            UsageEvent(
                operation=operation,
                tokens=int(tokens),
                success=success.lower() == "true",
                duration=float(duration),
            )
        )
    else:
        operations = logger.get_recent_operations(hours=args.recent)
        print(f"Recent Operations ({len(operations)} in last {args.recent}h):")
        for op in operations[-10:]:
            status = "OK" if op.get("success") else "FAIL"
            print(
                f"  {status} [{op['timestamp'][:19]}] {op['operation']} "
                f"({op.get('tokens', 0)} tokens)"
            )


if __name__ == "__main__":
    main()
