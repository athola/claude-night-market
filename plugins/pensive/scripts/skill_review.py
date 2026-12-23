"""Skill execution metrics for /pensive:skill-review.

Reads the JSONL logs abstract's skill hooks write under
``<claude home>/skills/logs/<plugin>/<skill>/<date>.jsonl`` and reports per
skill: executions, success rate, the windowed stability gap, Skill-tool load
time, and recent failures. Test, dogfood and fixture sessions are skipped:
fixture runs once wrote into the live store (Discussion #654).

What the numbers measure: an entry is written when the Skill tool call
returns. ``duration_ms`` spans loading SKILL.md, not the work the skill
guides over later turns, and ``outcome`` is "failure" only when that call
errors. A skill that loads and is then followed badly still logs a success.

Standard library only, Python 3.9.

Usage: skill_review.py [--plugin NAME] [--skill REF] [--unstable-only] [--top N]
                       [--all-plugins] [--recommendations]
                       [--format text|json] [--log-dir DIR]
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

# Copied from abstract/hooks/shared/stability.py (ADR-0006), since plugins
# cannot import each other. tests/unit/test_skill_review.py checks parity.
WINDOW = 5
RECENT_RUNS = 20
UNSTABLE = 0.3
CRITICAL = 0.5
MONITOR = 0.2

_SYNTHETIC_SESSION_PREFIXES = ("test-", "dogfood-", "fixture-")


def stability_gap(outcomes: list[int]) -> float:
    """Shortfall from perfect of the worst 5-run window in the last 20 runs."""
    if len(outcomes) < WINDOW:
        return 0.0
    recent = outcomes[-RECENT_RUNS:]
    rates = [
        sum(recent[i : i + WINDOW]) / WINDOW for i in range(len(recent) - WINDOW + 1)
    ]
    return 1.0 - min(rates)


def default_log_dir() -> Path:
    """The store abstract writes to: CLAUDE_CONFIG_DIR, CLAUDE_HOME, ~/.claude."""
    for name in ("CLAUDE_CONFIG_DIR", "CLAUDE_HOME"):
        value = os.environ.get(name)
        if value:
            return Path(value) / "skills" / "logs"
    return Path.home() / ".claude" / "skills" / "logs"


def is_real_entry(entry: object) -> bool:
    if not isinstance(entry, dict) or "skill" not in entry or "outcome" not in entry:
        return False
    context = entry.get("context")
    session = context.get("session_id", "") if isinstance(context, dict) else ""
    return not (session and session.startswith(_SYNTHETIC_SESSION_PREFIXES))


def _band(gap: float) -> str:
    if gap > CRITICAL:
        return "critical"
    if gap > UNSTABLE:
        return "unstable"
    if gap >= MONITOR:
        return "monitor"
    return "healthy"


def summarize(log_dir: Path) -> list[dict[str, Any]]:
    """Return one summary per skill, most executed first."""
    runs: dict[str, list[dict]] = defaultdict(list)
    for log_file in log_dir.rglob("*.jsonl"):
        text = log_file.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if is_real_entry(entry):
                runs[entry["skill"]].append(entry)

    summaries = []
    for skill, entries in runs.items():
        entries.sort(key=lambda e: str(e.get("timestamp", "")))
        outcomes = [1 if e["outcome"] == "success" else 0 for e in entries]
        timed = [
            e["duration_ms"]
            for e in entries
            if isinstance(e.get("duration_ms"), int) and e["duration_ms"] >= 0
        ]
        failures = [
            str(e.get("error") or "") for e in entries if e["outcome"] != "success"
        ]
        gap = round(stability_gap(outcomes), 2)
        summaries.append(
            {
                "skill": skill,
                "plugin": skill.split(":", 1)[0],
                "executions": len(entries),
                "success_rate": round(sum(outcomes) / len(outcomes), 2),
                "stability_gap": gap,
                "band": _band(gap),
                "timed_runs": len(timed),
                "median_load_ms": int(statistics.median(timed)) if timed else None,
                "first_seen": entries[0].get("timestamp"),
                "last_seen": entries[-1].get("timestamp"),
                "recent_failures": failures[::-1][:3],
            }
        )
    return sorted(summaries, key=lambda s: (-s["executions"], s["skill"]))


def by_plugin(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Roll skill summaries up to one row per plugin."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for s in summaries:
        groups[s["plugin"]].append(s)
    rows = []
    for plugin, skills in sorted(groups.items()):
        executions = sum(s["executions"] for s in skills)
        successes = sum(s["success_rate"] * s["executions"] for s in skills)
        rows.append(
            {
                "plugin": plugin,
                "skills": len(skills),
                "executions": executions,
                "success_rate": round(successes / executions, 2),
                "unstable": sum(s["stability_gap"] > UNSTABLE for s in skills),
            }
        )
    return rows


def _text(summaries: list[dict], recommendations: bool) -> str:
    lines = [
        "Skill Performance Review",
        "Load time is Skill-tool load time, not the skill's work; success means",
        "the Skill call returned without error.",
        "",
    ]
    for s in summaries:
        load = (
            f"{s['median_load_ms']}ms" if s["median_load_ms"] is not None else "untimed"
        )
        lines.append(
            f"{s['skill']}: {s['executions']} runs, {s['success_rate']:.0%} success, "
            f"gap {s['stability_gap']:.2f} ({s['band']}), median load {load}"
        )
        lines.extend(f"    failure: {f}" for f in s["recent_failures"] if f)
    if recommendations:
        for band in ("critical", "unstable", "monitor"):
            names = [s["skill"] for s in summaries if s["band"] == band]
            lines += ["", f"{band.upper()}: {', '.join(names) or 'none'}"]
        healthy = sum(s["band"] == "healthy" for s in summaries)
        lines += ["", f"HEALTHY: {healthy} skills"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Print the report the arguments select."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plugin")
    parser.add_argument("--skill")
    parser.add_argument("--unstable-only", action="store_true")
    parser.add_argument("--top", type=int)
    parser.add_argument("--all-plugins", action="store_true")
    parser.add_argument("--recommendations", action="store_true")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--log-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    log_dir = args.log_dir or default_log_dir()
    summaries = summarize(log_dir) if log_dir.is_dir() else []
    if args.plugin:
        summaries = [s for s in summaries if s["plugin"] == args.plugin]
    if args.skill:
        summaries = [s for s in summaries if s["skill"] == args.skill]
    if args.unstable_only:
        summaries = [s for s in summaries if s["stability_gap"] > UNSTABLE]
    if args.top is not None:
        summaries = summaries[: args.top]

    if args.format == "json":
        rows = by_plugin(summaries) if args.all_plugins else summaries
        print(json.dumps(rows, indent=2))
    elif not summaries:
        print(f"No skill executions recorded under {log_dir}.")
    elif args.all_plugins:
        for p in by_plugin(summaries):
            print(
                f"{p['plugin']}: {p['skills']} skills, {p['executions']} runs, "
                f"{p['success_rate']:.0%} success, {p['unstable']} unstable"
            )
    else:
        print(_text(summaries, args.recommendations))
    return 0


if __name__ == "__main__":
    sys.exit(main())
