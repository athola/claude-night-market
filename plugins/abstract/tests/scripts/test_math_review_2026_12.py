"""Regression tests for the December 2026 math review of abstract scripts."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

import aggregate_skill_logs
import auto_promote_learnings
from self_improve import aggregate

_UNTIMED_FAILING_SKILL = """\
## Skill Performance Summary

| Skill | Executions | Success Rate | Avg Duration | Rating |
|-------|------------|--------------|--------------|--------|
| `abstract:x` | 6 | 33.3% | N/A | N/A |

---

## High-Impact Issues

### abstract:x
**Type**: high_failure_rate
**Severity**: high
**Metric**: 33.3% success rate
**Detail**: 4/6 failures

---
"""


class TestUntimedFailingSkill:
    """AB-M1: a failing skill is promoted whether or not it was timed."""

    def test_summary_row_without_a_duration_parses(self) -> None:
        items = auto_promote_learnings.parse_improvement_items(_UNTIMED_FAILING_SKILL)
        (item,) = [i for i in items if i["type"] == "high_failure_rate"]

        assert item["executions"] == 6
        assert item["success_rate"] == pytest.approx(33.3)

    def test_issue_fields_carry_the_rate_without_a_summary_row(self) -> None:
        text = _UNTIMED_FAILING_SKILL.replace(
            "| `abstract:x` | 6 | 33.3% | N/A | N/A |\n", ""
        )
        items = auto_promote_learnings.parse_improvement_items(text)
        (item,) = [i for i in items if i["type"] == "high_failure_rate"]

        assert item["success_rate"] == pytest.approx(33.3)
        assert item["executions"] == 6
        assert (
            auto_promote_learnings.calculate_priority(item)
            > auto_promote_learnings.HIGH_PRIORITY_THRESHOLD
        )

    def test_missing_success_rate_is_an_error_not_a_pass(self) -> None:
        with pytest.raises(KeyError):
            auto_promote_learnings.calculate_priority(
                {"type": "high_failure_rate", "severity": "high", "executions": 6}
            )


def _digest(session: str, hits: int, days_ago: int) -> dict:
    when = datetime(2026, 12, 15, tzinfo=timezone.utc) - timedelta(days=days_ago)
    return {
        "session_id": session,
        "started": when.isoformat(),
        "signals": [{"kind": "hook_block", "fingerprint": "hook_block:x", "weight": 3}]
        * hits,
    }


_NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)


class TestGraduationTiers:
    """AB-M2: tiers follow the documented recurrence rule and only rise."""

    def test_one_session_never_reaches_tier_two(self) -> None:
        (row,) = aggregate([_digest("s1", 5, 1)], now=_NOW)

        assert row["tier"] == 1

    def test_three_hits_across_two_sessions_reach_tier_two(self) -> None:
        (row,) = aggregate([_digest("s1", 2, 1), _digest("s2", 1, 2)], now=_NOW)

        assert (row["occurrences"], row["sessions"]) == (3, 2)
        assert row["tier"] == 2

    def test_another_session_never_lowers_the_tier(self) -> None:
        base = [_digest("s1", 2, 1), _digest("s2", 2, 2), _digest("s3", 2, 3)]
        (before,) = aggregate(base, now=_NOW)
        (after,) = aggregate([*base, _digest("s4", 1, 4)], now=_NOW)

        assert after["tier"] >= before["tier"]
        assert after["score"] >= before["score"]


@pytest.mark.parametrize(
    ("trend", "label"),
    [(0.1, "improving"), (-0.1, "degrading"), (0.0, "flat")],
)
def test_trend_label_has_a_flat_band(trend: float, label: str) -> None:
    """AB-M5: a trend of exactly zero is flat, not degrading."""
    assert aggregate_skill_logs._trend_label(trend) == label


def test_unparseable_failure_rate_is_skipped_with_a_warning(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """LEARNINGS.md is input: an issue with no readable rate is skipped, not fatal."""
    text = (
        _UNTIMED_FAILING_SKILL.replace("| `abstract:x` | 6 | 33.3% | N/A | N/A |\n", "")
        .replace("33.3% success rate", "mostly failing")
        .replace("4/6 failures", "several failures")
    )
    items = auto_promote_learnings.parse_improvement_items(text)

    assert [i for i in items if i["type"] == "high_failure_rate"] == []
    assert "abstract:x" in capsys.readouterr().err
