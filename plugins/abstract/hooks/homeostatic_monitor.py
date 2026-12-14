#!/usr/bin/env python3
"""Homeostatic monitor hook for PostToolUse.

Reads stability gap from execution history and flags degrading
skills in the improvement queue. When a skill accumulates 3+
flags, it becomes eligible for auto-improvement. Evaluation windows
are advanced by skill_execution_logger through ``evaluate_window``,
because the logger has just written that run to the history.

Part of the self-adapting system. See: docs/adr/0006-self-adapting-skill-health.md
"""

from __future__ import annotations

# pyright: reportPossiblyUnboundVariable=false
import importlib
import json
import os
import sys
from pathlib import Path
from typing import Any, NamedTuple

# Allow importing from src/abstract/ and the co-located shared/ package
# when running as a hook.
_src = Path(__file__).resolve().parent.parent / "src"
if str(_src) not in sys.path:
    sys.path.insert(0, str(_src))
_hooks_dir = Path(__file__).resolve().parent
if str(_hooks_dir) not in sys.path:
    sys.path.insert(0, str(_hooks_dir))

from abstract.paths import get_claude_home  # noqa: E402 - import after path setup
from abstract.stdlib_helpers import (  # noqa: E402 - import after path setup
    SKILL_ADVICE_ENV,
    env_flag,
)
from shared.hook_io import read_hook_payload  # noqa: E402 - import after path setup
from shared.skill_utils import parse_skill_name  # noqa: E402 - import after path setup
from shared.stability import (  # noqa: E402 - import after path setup
    RECENT_RUNS,
    STABILITY_GAP_THRESHOLD,
    stability_gap_since,
)

try:
    from abstract.improvement_queue import ImprovementQueue, QueueEntry
    from abstract.paths import get_improvement_queue_path

    _HAS_QUEUE = True
except ImportError:
    _HAS_QUEUE = False

try:
    from abstract.improvement_memory import ImprovementMemory, ImprovementOutcome

    _HAS_MEMORY = True
except ImportError:
    _HAS_MEMORY = False

try:
    from abstract.performance_tracker import PerformanceTracker

    _HAS_TRACKER = True
except ImportError:
    _HAS_TRACKER = False

CRITICAL_GAP_THRESHOLD = 0.5


def _status(gap: float) -> str:
    """Health label for a stability gap."""
    if gap <= STABILITY_GAP_THRESHOLD:
        return "healthy"
    return "critical" if gap > CRITICAL_GAP_THRESHOLD else "degrading"


def _get_improvement_trend(claude_home: Path, skill_ref: str) -> float | None:
    """Fetch improvement trend from PerformanceTracker (best-effort)."""
    if not _HAS_TRACKER:
        return None
    tracker_file = claude_home / "skills" / "performance_history.json"
    tracker = PerformanceTracker(tracker_file)
    return tracker.get_improvement_trend(skill_ref)


def _build_output(
    skill_ref: str,
    gap: float,
    status: str,
    velocity: int,
    trend: float | None,
    **extra: Any,
) -> dict:
    """Build hookSpecificOutput dict."""
    payload: dict = {
        "hookEventName": "PostToolUse",
        "monitor": "homeostatic",
        "skill": skill_ref,
        "stability_gap": gap,
        "status": status,
        "stewardship_actions": velocity,
        "improvement_trend": trend,
    }
    payload.update(extra)
    return {"hookSpecificOutput": payload}


def _debug() -> bool:
    return os.environ.get("HOMEOSTATIC_MONITOR_DEBUG") == "1"


def _emit(output: dict) -> None:
    """Print what the session should see of a verdict (ADR-0006, #1053).

    The harness reads ``additionalContext`` and drops the report's other
    keys, so this prints one line: the skill's status, and what to run when
    the verdict triggered an improvement or a metacognitive review. Callers
    exit before it on a healthy verdict. HOMEOSTATIC_MONITOR_DEBUG=1 prints
    the whole report.

    The line reaches the session only with ABSTRACT_SKILL_ADVICE=1. Unset,
    it goes to stderr, and the verdict stays in the improvement queue for
    /abstract:improve-skills to read.
    """
    if _debug():
        print(json.dumps(output))
        return
    report = output["hookSpecificOutput"]
    context = (
        f"Skill {report['skill']} is {report['status']} across recent runs "
        f"(stability gap {report['stability_gap']:.2f}). Check its output "
        "before relying on it."
    )
    if report.get("metacognitive_needed"):
        context += (
            " It is due for improvement, and a review of the improvement "
            "process is recommended: Skill(abstract:metacognitive-self-mod)."
        )
    elif report.get("improvement_triggered"):
        context += " It is due for improvement: /abstract:improve-skills."
    if not env_flag(SKILL_ADVICE_ENV):
        sys.stderr.write(f"homeostatic_monitor: {context}\n")
        return
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": context,
                }
            }
        )
    )


def _needs_metacognition(claude_home: Path) -> bool:  # noqa: PLR0911 - multi-criteria check with early returns for clarity
    """Check if metacognitive analysis is warranted.

    Triggers when:
    1. Effectiveness rate < 50% (with >= 5 outcomes)
    2. Every 10 improvement outcomes (periodic check), once per tenth:
       the total is a count, and checking it on every flag recommended
       the pass on each flag until the next outcome, and forever once a
       skill reached the 100-outcome cap
    3. Most recent outcome was a regression

    Triggers 1 and 3 are level-triggered on purpose: low effectiveness and a
    latest regression stay true until an outcome changes them, and each
    flag while they hold is a reason to look. Only the periodic check is an
    event. Returns False if ImprovementMemory is unavailable.
    """
    min_outcomes = 5
    low_effectiveness = 0.5
    periodic_interval = 10
    try:
        if not _HAS_MEMORY:
            return False

        mem_file = claude_home / "skills" / "improvement_memory.json"
        if not mem_file.exists():
            return False
        mem = ImprovementMemory(mem_file)
        effective = mem.get_effective_strategies()
        failed = mem.get_failed_strategies()
        # Every recorded outcome is an attempt. Small gains and neutral
        # results are neither effective nor failed but still count.
        total = sum(len(v) for v in mem.outcomes.values())
        if total == 0:
            return False
        # Trigger 1: low effectiveness
        if total >= min_outcomes and len(effective) / total < low_effectiveness:
            return True
        # Trigger 2: periodic, recorded so one total fires once
        mark = claude_home / "skills" / "metacognition_periodic_total"
        if total % periodic_interval == 0 and (
            not mark.exists() or mark.read_text().strip() != str(total)
        ):
            mark.write_text(str(total))
            return True
        # Trigger 3: recent regression
        if failed:
            all_outcomes: list = []
            for skill_outcomes in mem.outcomes.values():
                all_outcomes.extend(skill_outcomes)
            if all_outcomes:
                all_outcomes.sort(key=lambda o: o.get("timestamp", ""))
                if all_outcomes[-1].get("outcome_type") == "failure":
                    return True
    except (OSError, KeyError) as e:
        sys.stderr.write(f"homeostatic_monitor: _needs_metacognition: {e}\n")
    return False


class SkillHealth(NamedTuple):
    """Computed health snapshot for one skill invocation."""

    gap: float
    velocity: int
    trend: float | None


def _flag_and_build_output(
    claude_home: Path,
    skill_ref: str,
    health: SkillHealth,
    session_id: str,
) -> dict | None:
    """Flag degrading skill in queue and return output dict.

    Reads ``health`` fields directly rather than destructuring. The bundle is
    constructed once at the call site and never re-exploded here.
    """
    queue_file = get_improvement_queue_path(claude_home)
    queue = ImprovementQueue(queue_file)

    if not queue.flag_skill(skill_ref, health.gap, session_id):
        return None  # under evaluation or review; caller handles None

    entry = queue.skills[skill_ref]
    status = _status(health.gap)
    trigger = queue.needs_improvement(skill_ref)

    # Check if metacognitive analysis is warranted
    metacognitive_needed = False
    if trigger:
        metacognitive_needed = _needs_metacognition(claude_home)
        sys.stderr.write(
            f"HOMEOSTATIC: {skill_ref} flagged {entry.flagged_count}x "
            f"(gap={health.gap:.2f}), improvement eligible"
            f"{' [metacognitive recommended]' if metacognitive_needed else ''}\n"
        )

    return _build_output(
        skill_ref,
        health.gap,
        status,
        health.velocity,
        health.trend,
        flagged_count=entry.flagged_count,
        improvement_triggered=trigger,
        metacognitive_needed=metacognitive_needed,
    )


def _mean(outcomes: list[float]) -> float:
    return sum(outcomes) / len(outcomes)


def _record_window_outcome(
    claude_home: Path, skill_ref: str, entry: QueueEntry, accuracies: list[float]
) -> None:
    """Write the closed window's measured scores to the learning stores.

    ``before_score`` is the success rate over the runs that preceded the
    window and ``after_score`` the rate inside it, so ImprovementMemory
    classifies the change as success, failure or neutral from data. A
    window opened without a history position has no measured "before".
    """
    start = entry.eval_history_start
    before_runs = accuracies[max(0, start - RECENT_RUNS) : start]
    window_runs = accuracies[start:]
    if not before_runs or not window_runs:
        return
    after_score = _mean(window_runs)
    version = entry.eval_version
    if _HAS_MEMORY:
        ImprovementMemory(
            claude_home / "skills" / "improvement_memory.json"
        ).record_improvement_outcome(
            skill_ref,
            ImprovementOutcome(
                version=version,
                change_summary=entry.eval_change_summary,
                before_score=_mean(before_runs),
                after_score=after_score,
            ),
        )
    if _HAS_TRACKER:
        PerformanceTracker(
            claude_home / "skills" / "performance_history.json"
        ).record_generation(skill_ref, version, after_score)


def _advance_evaluation(  # noqa: PLR0911 - one early return per way a window is not advanced
    claude_home: Path, skill_ref: str, accuracies: list[float]
) -> dict[str, Any] | None:
    """Count this execution toward an open evaluation window.

    ``flag_skill`` refuses an evaluating skill, so this is the only path
    that moves one out of ``evaluating``: each execution is recorded and
    the window is decided once it holds ``eval_target`` of them. The gap
    recorded is over the outcomes since the window opened only.

    Returns:
        Output fields for the hook report, plus ``window_gap``, or None
        when the skill is not under evaluation, its window was abandoned,
        or another process decided it first. A missing queue file is not
        created.

    """
    queue_file = get_improvement_queue_path(claude_home)
    if not queue_file.exists():
        return None
    queue = ImprovementQueue(queue_file)
    entry = queue.skills.get(skill_ref)
    if entry is None or entry.status != "evaluating":
        return None
    if len(accuracies) <= entry.eval_history_start:
        # The history was reset under the window (a corrupt file is set
        # aside and restarted), so no run since the window opened is left
        # to judge. An empty slice would score as a perfect gap.
        queue.abandon_evaluation(
            skill_ref, "history no longer reaches the window's start"
        )
        return None
    window_gap = stability_gap_since(accuracies, entry.eval_history_start)
    if not queue.record_eval_execution(skill_ref, window_gap):
        return None
    if not queue.is_eval_complete(skill_ref):
        entry = queue.skills[skill_ref]
        return {
            "window_gap": window_gap,
            "evaluation": {
                "executions": entry.eval_executions,
                "target": entry.eval_target,
            },
        }
    decision = queue.evaluate(skill_ref)
    if decision not in ("promote", "pending_rollback_review"):
        return None
    sys.stderr.write(f"HOMEOSTATIC: {skill_ref} evaluation finished: {decision}\n")
    _record_window_outcome(claude_home, skill_ref, queue.skills[skill_ref], accuracies)
    return {"window_gap": window_gap, "evaluation_decision": decision}


def evaluate_window(
    claude_home: Path, skill_ref: str, accuracies: list[float]
) -> dict | None:
    """Advance an open evaluation window and return its hook report.

    Called by skill_execution_logger after it writes the run, so
    ``accuracies`` always ends with that run. Run from this hook instead,
    the read raced the logger's write and could miss the run.

    Returns:
        The report fields, or None when the skill is not under evaluation
        or the window could not be recorded.

    """
    if not _HAS_QUEUE:
        return None
    try:
        evaluation = _advance_evaluation(claude_home, skill_ref, accuracies)
        if evaluation is None:
            return None
        try:
            trend = _get_improvement_trend(claude_home, skill_ref)
        except (OSError, ValueError, KeyError) as e:
            sys.stderr.write(f"homeostatic_monitor: tracker error: {e}\n")
            trend = None
    except (OSError, ValueError) as e:
        sys.stderr.write(
            f"homeostatic_monitor: evaluation not recorded for {skill_ref}: {e}\n"
        )
        return None
    window_gap = evaluation.pop("window_gap")
    report: dict = _build_output(
        skill_ref,
        window_gap,
        _status(window_gap),
        _stewardship_velocity(_project_dir()),
        trend,
        **evaluation,
    )["hookSpecificOutput"]
    return report


# Stewardship integration: lightweight velocity read


def _project_dir() -> Path:
    """Resolve the project the tracker writes under.

    The harness sets CLAUDE_PROJECT_DIR for every hook. The process cwd
    follows any cd the session ran, so it is used only when the variable
    is absent, as when the hook runs by hand.
    """
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())


def _stewardship_velocity(project_dir: Path) -> int:
    """Count stewardship actions (0 if tracker absent).

    leyline's stewardship_tracker.py records to ``.claude/stewardship``
    under the project root, which ``_project_dir`` resolves.
    """
    actions_file = project_dir / ".claude" / "stewardship" / "actions.jsonl"
    if not actions_file.exists():
        return 0
    try:
        return sum(
            1
            for line in actions_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    except FileNotFoundError:
        return 0
    except OSError as e:
        sys.stderr.write(f"homeostatic_monitor: failed to read {actions_file}: {e}\n")
        return 0


def read_history(claude_home: Path) -> dict:
    """Read execution history from .history.json."""
    history_file = claude_home / "skills" / "logs" / ".history.json"
    if not history_file.exists():
        return {}
    try:
        data = json.loads(history_file.read_text())
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        sys.stderr.write(f"homeostatic_monitor: corrupt history file {history_file}\n")
        return {}
    except OSError as e:
        sys.stderr.write(
            f"homeostatic_monitor: failed to read history file {history_file}: {e}\n"
        )
        return {}


def calculate_stability_gap(history_entry: dict) -> float:
    """Windowed stability gap of a skill's pass/fail history (shared.stability)."""
    stability = importlib.import_module("shared.stability")
    return float(stability.stability_gap(history_entry.get("accuracies", [])))


def main() -> None:
    """PostToolUse hook entry point."""
    try:
        payload = read_hook_payload()
        tool_name = payload["tool_name"]
        if tool_name != "Skill":
            sys.exit(0)

        tool_input = payload["tool_input"]
        if not tool_input.get("skill", ""):
            sys.exit(0)
        # The logger keys .history.json this way. A raw name such as
        # "proof-of-work" is stored as "unknown:proof-of-work".
        plugin, skill = parse_skill_name(tool_input)
        skill_ref = f"{plugin}:{skill}"

        claude_home = get_claude_home()
        history = read_history(claude_home)
        skill_history = history.get(skill_ref)

        if not skill_history:
            sys.exit(0)

        gap = calculate_stability_gap(skill_history)
        if gap <= STABILITY_GAP_THRESHOLD and not _debug():
            # Nothing is printed for a healthy skill, so nothing more is read.
            sys.exit(0)

        try:
            trend = _get_improvement_trend(claude_home, skill_ref)
        except Exception as e:
            sys.stderr.write(f"homeostatic_monitor: tracker error: {e}\n")
            trend = None

        velocity = _stewardship_velocity(_project_dir())

        if gap <= STABILITY_GAP_THRESHOLD:
            _emit(_build_output(skill_ref, gap, "healthy", velocity, trend))
            sys.exit(0)

        if not _HAS_QUEUE:
            sys.stderr.write(
                f"homeostatic_monitor: ImprovementQueue unavailable, "
                f"skipping queue ops for {skill_ref} (gap={gap:.2f})\n"
            )
            _emit(_build_output(skill_ref, gap, _status(gap), velocity, trend))
            sys.exit(0)

        # Skill is degrading: flag it in the queue via ImprovementQueue
        health = SkillHealth(gap, velocity, trend)
        try:
            output = _flag_and_build_output(
                claude_home, skill_ref, health, payload["session_id"]
            )
        except OSError as e:
            # A read-only or full ~/.claude: the queue cannot be locked or
            # written, but the health report still holds.
            sys.stderr.write(
                f"homeostatic_monitor: queue not updated for {skill_ref}: {e}\n"
            )
            output = _build_output(skill_ref, gap, _status(gap), velocity, trend)
        if output is None:
            sys.exit(0)
        _emit(output)
        sys.exit(0)

    except (json.JSONDecodeError, OSError, KeyError, TypeError, ValueError) as e:
        # TypeError and ValueError were missing while sibling hooks catch
        # them: a payload whose fields have the wrong type reaches this
        # code as a TypeError, and an unparseable field as a ValueError.
        # Either one escaped as a traceback on stderr with a nonzero exit,
        # which for a hook is the same outcome, minus the label that says
        # which hook it was.
        sys.stderr.write(f"homeostatic_monitor error: {e}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
