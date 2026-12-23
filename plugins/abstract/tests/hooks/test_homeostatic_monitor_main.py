"""In-process tests for homeostatic_monitor.main() branches and error paths.

The subprocess tests in test_homeostatic_monitor_input.py drive the
stdin contract. These run main() in-process, so each early exit, the
queue paths, and the degraded-dependency paths are exercised and counted.
"""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

import pytest

_HOOKS_DIR = Path(__file__).resolve().parents[2] / "hooks"
if str(_HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(_HOOKS_DIR))

import homeostatic_monitor as hm  # noqa: E402 - import after sys.path setup

SKILL = "abstract:skill-auditor"
# Worst five-run window rates: 0.8 healthy (gap 0.2), 0.6 degrading
# (gap 0.4), 0.4 critical (gap 0.6).
HEALTHY = [1, 1, 1, 1, 0]
DEGRADING = [1, 1, 0, 0, 1]
CRITICAL = [1, 0, 0, 0, 1]


def _seed(home: Path, accuracies: list[int], skill: str = SKILL) -> None:
    logs = home / "skills" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / ".history.json").write_text(
        json.dumps({skill: {"accuracies": accuracies, "durations": []}})
    )


@pytest.fixture(autouse=True)
def _skill_advice_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Opt in to the verdict line; the default-off test unsets it."""
    monkeypatch.setenv("ABSTRACT_SKILL_ADVICE", "1")


def _run_main(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    home: Path,
    payload: dict,
    *,
    debug: bool = True,
) -> tuple[int, str, str]:
    """Run main(). ``debug`` prints the full report these tests read."""
    monkeypatch.setenv("CLAUDE_HOME", str(home))
    if debug:
        monkeypatch.setenv("HOMEOSTATIC_MONITOR_DEBUG", "1")
    else:
        monkeypatch.delenv("HOMEOSTATIC_MONITOR_DEBUG", raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit) as exc:
        hm.main()
    out = capsys.readouterr()
    return exc.value.code, out.out, out.err


def _skill_payload(skill: str = SKILL) -> dict:
    return {
        "tool_name": "Skill",
        "tool_input": {"skill": skill},
        "session_id": "sess-1",
    }


class TestEarlyExits:
    """Payloads with nothing to judge exit 0 and print nothing."""

    @pytest.mark.unit
    def test_payload_without_skill_ref_prints_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        _seed(tmp_path, CRITICAL)
        payload = {"tool_name": "Skill", "tool_input": {}, "session_id": "s"}

        code, out, _ = _run_main(monkeypatch, capsys, tmp_path, payload)

        assert (code, out) == (0, "")

    @pytest.mark.unit
    def test_skill_absent_from_history_prints_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        _seed(tmp_path, CRITICAL, skill="other:skill")

        code, out, _ = _run_main(monkeypatch, capsys, tmp_path, _skill_payload())

        assert (code, out) == (0, "")
        assert not (tmp_path / "skills" / "improvement-queue.json").exists()


class TestReadHistoryErrors:
    """read_history degrades to empty on unreadable or mis-shaped files."""

    @pytest.mark.unit
    def test_unreadable_history_is_reported_and_empty(
        self, tmp_path: Path, capsys: pytest.CaptureFixture
    ) -> None:
        (tmp_path / "skills" / "logs" / ".history.json").mkdir(parents=True)

        assert hm.read_history(tmp_path) == {}
        assert "failed to read history file" in capsys.readouterr().err

    @pytest.mark.unit
    def test_non_object_history_is_empty(self, tmp_path: Path) -> None:
        logs = tmp_path / "skills" / "logs"
        logs.mkdir(parents=True)
        (logs / ".history.json").write_text("[1, 2, 3]")

        assert hm.read_history(tmp_path) == {}


class TestDegradedDependencies:
    """Missing or failing optional modules never stop the verdict."""

    @pytest.mark.unit
    def test_tracker_error_is_reported_and_trend_is_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        """A tracker entry without skill_ref raises KeyError inside the trend."""
        _seed(tmp_path, HEALTHY)
        (tmp_path / "skills" / "performance_history.json").write_text(
            json.dumps({"history": [{"version": "1.0.0", "score": 0.5}]})
        )

        code, out, err = _run_main(monkeypatch, capsys, tmp_path, _skill_payload())

        assert code == 0
        verdict = json.loads(out)["hookSpecificOutput"]
        assert verdict["status"] == "healthy"
        assert verdict["improvement_trend"] is None
        assert "homeostatic_monitor: tracker error" in err

    @pytest.mark.unit
    def test_trend_is_none_when_tracker_module_is_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(hm, "_HAS_TRACKER", False)

        assert hm._get_improvement_trend(tmp_path, SKILL) is None
        assert not (tmp_path / "skills" / "performance_history.json").exists()

    @pytest.mark.unit
    def test_degrading_without_queue_reports_and_skips_queue(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        _seed(tmp_path, DEGRADING)
        monkeypatch.setattr(hm, "_HAS_QUEUE", False)

        code, out, err = _run_main(monkeypatch, capsys, tmp_path, _skill_payload())

        assert code == 0
        assert json.loads(out)["hookSpecificOutput"]["status"] == "degrading"
        assert "ImprovementQueue unavailable" in err
        assert not (tmp_path / "skills" / "improvement-queue.json").exists()

    @pytest.mark.unit
    def test_critical_without_queue_reports_critical(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        """Both fallback branches hardcoded "degrading" (ABS-8)."""
        _seed(tmp_path, CRITICAL)
        monkeypatch.setattr(hm, "_HAS_QUEUE", False)

        code, out, _err = _run_main(monkeypatch, capsys, tmp_path, _skill_payload())

        assert code == 0
        assert json.loads(out)["hookSpecificOutput"]["status"] == "critical"

    @pytest.mark.unit
    @pytest.mark.skipif(
        os.geteuid() == 0, reason="root ignores directory write permission"
    )
    def test_read_only_claude_home_warns_and_skips_the_queue(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        """A read-only ~/.claude costs the queue update, not the hook."""
        _seed(tmp_path, DEGRADING)
        skills = tmp_path / "skills"
        skills.chmod(0o500)
        try:
            code, out, err = _run_main(monkeypatch, capsys, tmp_path, _skill_payload())
        finally:
            skills.chmod(0o700)

        assert code == 0
        assert json.loads(out)["hookSpecificOutput"]["status"] == "degrading"
        assert "queue not updated" in err
        assert not (skills / "improvement-queue.json").exists()

    @pytest.mark.unit
    def test_malformed_memory_outcome_is_reported_not_raised(
        self, tmp_path: Path, capsys: pytest.CaptureFixture
    ) -> None:
        """An outcome missing 'improvement' raises KeyError in the memory API."""
        skills = tmp_path / "skills"
        skills.mkdir()
        (skills / "improvement_memory.json").write_text(
            json.dumps({"insights": {}, "outcomes": {SKILL: [{"timestamp": "t"}]}})
        )

        assert hm._needs_metacognition(tmp_path) is False
        assert "_needs_metacognition" in capsys.readouterr().err


class TestQueueFlagging:
    """A degrading skill is flagged, rated, and escalated on the third flag."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("accuracies", "status"),
        [(DEGRADING, "degrading"), (CRITICAL, "critical")],
        ids=["gap-0.4", "gap-0.6"],
    )
    def test_flag_status_follows_the_critical_threshold(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys,
        accuracies: list[int],
        status: str,
    ) -> None:
        _seed(tmp_path, accuracies)

        code, out, _ = _run_main(monkeypatch, capsys, tmp_path, _skill_payload())

        verdict = json.loads(out)["hookSpecificOutput"]
        assert code == 0
        assert verdict["status"] == status
        assert verdict["flagged_count"] == 1
        assert verdict["improvement_triggered"] is False

    @pytest.mark.unit
    def test_third_flag_triggers_improvement_and_says_so(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        _seed(tmp_path, DEGRADING)
        for _ in range(2):
            _run_main(monkeypatch, capsys, tmp_path, _skill_payload())

        code, out, err = _run_main(monkeypatch, capsys, tmp_path, _skill_payload())

        verdict = json.loads(out)["hookSpecificOutput"]
        assert code == 0
        assert verdict["flagged_count"] == 3
        assert verdict["improvement_triggered"] is True
        assert f"HOMEOSTATIC: {SKILL} flagged 3x" in err

    @pytest.mark.unit
    @pytest.mark.parametrize("held", ["evaluating", "pending_rollback_review"])
    def test_skill_under_evaluation_is_not_reflagged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys, held: str
    ) -> None:
        _seed(tmp_path, DEGRADING)
        queue_file = tmp_path / "skills" / "improvement-queue.json"
        entry = {
            "skill_name": SKILL,
            "stability_gap": 0.4,
            "flagged_count": 0,
            "last_flagged": "",
            "execution_ids": [],
            "status": held,
        }
        if held == "evaluating":
            entry["eval_start"] = "2026-01-01T00:00:00+00:00"
        queue_file.write_text(json.dumps({"skills": {SKILL: entry}}))

        code, out, _ = _run_main(monkeypatch, capsys, tmp_path, _skill_payload())

        assert code == 0
        stored = json.loads(queue_file.read_text())["skills"][SKILL]
        assert stored["flagged_count"] == 0
        # The logger counts the run toward the window (#1018); the monitor
        # neither flags nor reports an evaluating skill.
        assert out == ""


class TestWhatTheSessionSees:
    """Only a degrading verdict reaches the model, as one line (ADR-0006)."""

    @pytest.mark.unit
    def test_healthy_skill_prints_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        _seed(tmp_path, HEALTHY)

        code, out, _ = _run_main(
            monkeypatch, capsys, tmp_path, _skill_payload(), debug=False
        )

        assert code == 0
        assert out == ""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "case",
        [
            (DEGRADING, "degrading", "0.40", True),
            (CRITICAL, "critical", "0.60", True),
            (DEGRADING, "degrading", "0.40", False),
        ],
        ids=["degrading", "critical", "degrading-without-queue"],
    )
    def test_unstable_skill_emits_one_context_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys, case: tuple
    ) -> None:
        accuracies, status, gap, has_queue = case
        monkeypatch.setattr(hm, "_HAS_QUEUE", has_queue)
        _seed(tmp_path, accuracies)

        code, out, _ = _run_main(
            monkeypatch, capsys, tmp_path, _skill_payload(), debug=False
        )

        assert code == 0
        assert json.loads(out) == {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": (
                    f"Skill {SKILL} is {status} across recent runs "
                    f"(stability gap {gap}). Check its output before "
                    "relying on it."
                ),
            }
        }

    @pytest.mark.unit
    def test_unstable_verdict_stays_out_of_context_without_opt_in(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        """GIVEN a degrading skill and ABSTRACT_SKILL_ADVICE unset
        WHEN the monitor runs
        THEN stdout is empty, the line goes to stderr, and the skill is
        still flagged in the queue for /abstract:improve-skills
        """
        _seed(tmp_path, DEGRADING)
        monkeypatch.delenv("ABSTRACT_SKILL_ADVICE")

        code, out, err = _run_main(
            monkeypatch, capsys, tmp_path, _skill_payload(), debug=False
        )

        assert code == 0
        assert out == ""
        assert f"Skill {SKILL} is degrading" in err
        queue = json.loads((tmp_path / "skills" / "improvement-queue.json").read_text())
        assert SKILL in json.dumps(queue)

    @pytest.mark.unit
    def test_debug_flag_prints_the_full_report(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        _seed(tmp_path, HEALTHY)

        _, out, _ = _run_main(monkeypatch, capsys, tmp_path, _skill_payload())

        assert json.loads(out)["hookSpecificOutput"]["status"] == "healthy"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("extra", "phrase"),
    [
        ({"improvement_triggered": True}, "/abstract:improve-skills"),
        (
            {"improvement_triggered": True, "metacognitive_needed": True},
            "Skill(abstract:metacognitive-self-mod)",
        ),
    ],
    ids=["improvement", "metacognitive"],
)
def test_a_triggered_improvement_reaches_the_session(
    monkeypatch: pytest.MonkeyPatch, capsys, extra: dict, phrase: str
) -> None:
    """GIVEN a verdict that triggered improvement or metacognition
    WHEN it is emitted outside debug mode
    THEN the one context line the session sees names what to run
    """
    monkeypatch.delenv("HOMEOSTATIC_MONITOR_DEBUG", raising=False)
    monkeypatch.setenv("ABSTRACT_SKILL_ADVICE", "1")
    output = hm._build_output(SKILL, 0.6, "critical", 0, None, **extra)

    hm._emit(output)

    context = json.loads(capsys.readouterr().out)["hookSpecificOutput"][
        "additionalContext"
    ]
    assert phrase in context
