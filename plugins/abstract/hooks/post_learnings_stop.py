#!/usr/bin/env python3
"""Post learnings to GitHub Discussions on session Stop.

Posting is opt-in: it runs only with ABSTRACT_GITHUB_POSTING=1. Unset,
the hook still runs the insight lenses, files their findings in the
memory palace and saves the metrics snapshot, but makes no network call.

Decoupled from the UserPromptSubmit aggregation hook to avoid the
2-second timeout.  Stop hooks run once per session and have a
separate timeout budget (10 s), which is enough for the 5 sequential
GraphQL calls that post_learnings requires.

Part of the improvement feedback loop (Issue #69).
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

_START = time.monotonic()
_BUDGET_SECONDS = 8.5  # Leave headroom within 10s hook timeout
# Skip the lens pass rather than start one that cannot finish in the budget.
_MIN_LENS_SECONDS = 2.0
_MIN_STAGE_SECONDS = 3.0

# ------------------------------------------------------------------
# Path setup: same pattern as aggregate_learnings_daily.py
# ------------------------------------------------------------------
_hooks_dir = Path(__file__).resolve().parent
_candidate_dirs = [
    _hooks_dir.parent / "scripts",
    _hooks_dir.parent.parent / "scripts",
    _hooks_dir / "scripts",
]
for _d in _candidate_dirs:
    if _d.is_dir() and str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
if str(_hooks_dir) not in sys.path:
    sys.path.insert(0, str(_hooks_dir))

_src = _hooks_dir.parent / "src"
if str(_src) not in sys.path:
    sys.path.insert(0, str(_src))

from abstract.paths import (  # noqa: E402 - import after path setup
    get_config_dir,
    get_learnings_path,
    get_log_directory,
)
from abstract.stdlib_helpers import (  # noqa: E402 - import after path setup
    GITHUB_POSTING_ENV,
    env_flag,
)
from shared.best_effort import best_effort  # noqa: E402 - import after path setup

_HOOK = "post_learnings_stop"

try:
    from auto_promote_learnings import (
        run_auto_promote as _promote,
    )
    from post_learnings_to_discussions import (
        post_learnings as _post_learnings,
    )

    _HAS_SCRIPTS = True
except ImportError:
    _HAS_SCRIPTS = False

try:
    from aggregate_skill_logs import aggregate_logs
    from insight_analyzer import build_context, run_analysis
    from insight_registry import InsightRegistry
    from post_insights_to_discussions import post_findings

    _HAS_INSIGHT_ENGINE = True
except ImportError:
    _HAS_INSIGHT_ENGINE = False

try:
    from insight_palace_bridge import ingest_findings as _ingest_to_palace

    _HAS_PALACE_BRIDGE = True
except ImportError:
    _HAS_PALACE_BRIDGE = False


def _learnings_have_content() -> bool:
    """Check whether LEARNINGS.md has skills worth posting."""
    learnings = get_learnings_path()
    if not learnings.exists():
        return False
    try:
        text = learnings.read_text()
        # The aggregator writes "Skills Analyzed: 0" when empty
        return "**Skills Analyzed**: 0" not in text
    except OSError:
        return False


def _skipped_stage_file() -> Path:
    return get_config_dir() / "stop-hook-skipped-stage"


def _stage_order() -> list[tuple[str, Callable[[], object]]]:
    """Return the gh stages, the one last skipped for budget first.

    In a fixed order, an auto-promote slow enough to spend the budget
    starved post-learnings on every Stop.
    """
    stages: list[tuple[str, Callable[[], object]]] = [
        ("auto-promote", _promote),
        ("post-learnings", _post_learnings),
    ]
    try:
        skipped = _skipped_stage_file().read_text().strip()
    except OSError:
        skipped = ""
    return sorted(stages, key=lambda stage: stage[0] != skipped)


def _record_skipped(label: str | None) -> None:
    """Remember the stage skipped this Stop, or forget it when none was."""
    path = _skipped_stage_file()
    try:
        if label is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(label)
    except OSError as exc:
        print(f"[post_learnings_stop] stage order not saved: {exc}", file=sys.stderr)


def main() -> None:
    """Stop-hook entry point: promote and post learnings."""
    # Read and discard stdin (hook protocol sends JSON payload)
    try:
        raw = sys.stdin.read()
        if raw.strip():
            json.loads(raw)
    except (ValueError, OSError, EOFError):
        pass  # Hook protocol: stdin may be empty, closed, or malformed

    if not _HAS_SCRIPTS or not _learnings_have_content():
        return

    if env_flag(GITHUB_POSTING_ENV):
        _run_posting_stages()

    # Run insight engine lenses if budget remains
    remaining = _BUDGET_SECONDS - (time.monotonic() - _START)
    if _HAS_INSIGHT_ENGINE and remaining > _MIN_LENS_SECONDS:
        best_effort(_HOOK, "insight-engine", _run_insight_lenses)
    elif _HAS_INSIGHT_ENGINE:
        print(
            f"[post_learnings_stop] skipping insight lenses "
            f"({remaining:.1f}s remaining)",
            file=sys.stderr,
        )


def _run_posting_stages() -> None:
    """Run auto-promote and post-learnings within the Stop budget."""
    # Each gh stage needs seconds; one started near the Stop timeout is
    # killed mid-write, which can post a discussion and never record it.
    skipped: list[str] = []
    for label, stage in _stage_order():
        remaining = _BUDGET_SECONDS - (time.monotonic() - _START)
        if remaining <= _MIN_STAGE_SECONDS:
            print(
                f"[post_learnings_stop] skipping {label} ({remaining:.1f}s remaining)",
                file=sys.stderr,
            )
            skipped.append(label)
            continue
        best_effort(_HOOK, label, stage)
    _record_skipped(skipped[0] if skipped else None)


def _lens_inputs_file() -> Path:
    return get_config_dir() / "insight-lens-inputs"


def _lens_inputs() -> list[object]:
    """Fingerprint what the lenses read: the logs, and today's date.

    The date is part of it because the 30-day window moves even when no
    log changes.
    """
    count = size = newest = 0
    for dirpath, _dirs, files in os.walk(get_log_directory()):
        for name in files:
            try:
                st = os.stat(os.path.join(dirpath, name))
            except OSError:
                continue
            count += 1
            size += st.st_size
            newest = max(newest, st.st_mtime_ns)
    today = datetime.now(timezone.utc).date().isoformat()
    return [today, count, size, newest]


def _lenses_already_ran(inputs: list[object]) -> bool:
    try:
        return bool(json.loads(_lens_inputs_file().read_text()) == inputs)
    except (OSError, ValueError):
        return False


def _record_lens_inputs(inputs: list[object]) -> None:
    path = _lens_inputs_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(inputs))
    except OSError:
        pass


def _run_insight_lenses() -> None:
    """Run lightweight insight lenses, and post findings when opted in.

    Skipped when the logs have not changed since the last completed pass,
    so an idle Stop does not re-ingest the same findings into the palace.
    """
    inputs = _lens_inputs()
    if _lenses_already_ran(inputs):
        return
    _run_lens_pass()
    _record_lens_inputs(inputs)


def _run_lens_pass() -> None:
    """Run lightweight insight lenses, and post findings when opted in."""
    result = aggregate_logs(days_back=30)
    registry = InsightRegistry()
    previous_snapshot = registry.load_snapshot()

    ctx = build_context(
        metrics=result.metrics_by_skill,
        trigger="stop",
        previous_snapshot=previous_snapshot if previous_snapshot else None,
    )

    findings = run_analysis(ctx, weight_filter="lightweight")
    if not findings:
        return

    posted = (
        post_findings(findings, registry=registry)
        if env_flag(GITHUB_POSTING_ENV)
        else []
    )

    # Ingest findings into memory palace if available
    if _HAS_PALACE_BRIDGE:
        remaining = _BUDGET_SECONDS - (time.monotonic() - _START)
        best_effort(
            _HOOK,
            "palace-bridge",
            lambda: _ingest_to_palace(findings, budget_remaining=remaining),
        )

    # Save current metrics as snapshot for next delta comparison
    snapshot = {
        skill: {
            "success_rate": m.success_rate,
            "avg_duration_ms": m.avg_duration_ms,
            "total_executions": m.total_executions,
        }
        for skill, m in result.metrics_by_skill.items()
    }
    registry.save_snapshot(snapshot)

    if posted:
        print(
            f"[post_learnings_stop] posted {len(posted)} insight(s)",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
