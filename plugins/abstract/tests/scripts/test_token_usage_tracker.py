"""token_usage_tracker.py: per-skill token counts against an optimal limit.

Tokens are estimated as characters // 4. A skill at or under the limit
counts as optimal; one above it counts as over the limit.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from token_usage_tracker import TokenUsageTracker  # noqa: E402 - needs path above


def _write_skill(root: Path, name: str, chars: int) -> Path:
    skill_file = root / name / "SKILL.md"
    skill_file.parent.mkdir(parents=True)
    skill_file.write_text("x" * chars, encoding="utf-8")
    return skill_file


@pytest.mark.unit
def test_empty_directory_reports_zero_everything(tmp_path: Path) -> None:
    """GIVEN a directory with no SKILL.md
    WHEN usage is tracked
    THEN every counter is zero.
    """
    assert TokenUsageTracker(tmp_path).track_usage() == {
        "total_skills": 0,
        "total_tokens": 0,
        "average_tokens": 0,
        "skills_over_limit": 0,
        "optimal_usage_count": 0,
    }


@pytest.mark.unit
def test_tokens_are_a_quarter_of_characters_and_averaged(tmp_path: Path) -> None:
    """GIVEN skills of 400 and 800 characters
    WHEN usage is tracked
    THEN tokens are 100 and 200, total 300, average 150.
    """
    _write_skill(tmp_path, "a", 400)
    _write_skill(tmp_path, "b", 800)

    usage = TokenUsageTracker(tmp_path).track_usage()

    assert usage["total_skills"] == 2
    assert usage["total_tokens"] == 300
    assert usage["average_tokens"] == 150


@pytest.mark.unit
def test_skill_exactly_at_limit_is_optimal_and_one_over_is_not(
    tmp_path: Path,
) -> None:
    """GIVEN one skill at the limit and one a token above it
    WHEN usage is tracked
    THEN only the larger counts as over the limit.
    """
    _write_skill(tmp_path, "at", 40)  # 10 tokens
    _write_skill(tmp_path, "over", 44)  # 11 tokens

    usage = TokenUsageTracker(tmp_path, optimal_limit=10).track_usage()

    assert usage["skills_over_limit"] == 1
    assert usage["optimal_usage_count"] == 1


@pytest.mark.unit
def test_undecodable_skill_is_skipped_but_still_counted_in_total_skills(
    tmp_path: Path,
) -> None:
    """GIVEN one valid skill and one that is not UTF-8
    WHEN usage is tracked
    THEN the bad file adds no tokens and no limit bucket, and the rest is read.
    """
    _write_skill(tmp_path, "good", 400)
    bad = tmp_path / "bad" / "SKILL.md"
    bad.parent.mkdir()
    bad.write_bytes(b"\xff\xfe\xfa")

    usage = TokenUsageTracker(tmp_path).track_usage()

    assert usage["total_tokens"] == 100
    assert usage["optimal_usage_count"] == 1
    assert usage["skills_over_limit"] == 0
    assert usage["total_skills"] == 2


@pytest.mark.unit
def test_report_lists_directory_totals_and_limit(tmp_path: Path) -> None:
    """GIVEN one 400-character skill and a limit of 50
    WHEN the report is built
    THEN it names the directory, thousands-separated totals and the limit.
    """
    _write_skill(tmp_path, "a", 40_000)  # 10,000 tokens

    report = TokenUsageTracker(tmp_path, optimal_limit=50).get_usage_report()

    assert report.startswith("# Token Usage Report")
    assert f"**Skills Directory:** {tmp_path}" in report
    assert "**Total Tokens:** 10,000" in report
    assert "**Skills Over Limit (50):** 1" in report
    assert "**Optimal Usage (≤50):** 0" in report


@pytest.mark.unit
def test_cli_writes_report_to_output_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GIVEN the script run as a program with --output
    WHEN it finishes
    THEN the report is in the output file.
    """
    skills = tmp_path / "skills"
    _write_skill(skills, "a", 400)
    out = tmp_path / "report.md"
    monkeypatch.setattr(
        sys,
        "argv",
        ["token_usage_tracker.py", str(skills), "--output", str(out)],
    )

    runpy.run_path(str(SCRIPTS / "token_usage_tracker.py"), run_name="__main__")

    assert "**Total Skills:** 1" in out.read_text(encoding="utf-8")


@pytest.mark.unit
def test_cli_honors_optimal_limit_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GIVEN --optimal-limit 5 and a 100-token skill
    WHEN the script runs
    THEN the skill is reported over the limit.
    """
    skills = tmp_path / "skills"
    _write_skill(skills, "a", 400)
    out = tmp_path / "report.md"
    monkeypatch.setattr(
        sys,
        "argv",
        ["t.py", str(skills), "--optimal-limit", "5", "--output", str(out)],
    )

    runpy.run_path(str(SCRIPTS / "token_usage_tracker.py"), run_name="__main__")

    assert "**Skills Over Limit (5):** 1" in out.read_text(encoding="utf-8")


@pytest.mark.unit
def test_cli_exits_one_when_output_cannot_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GIVEN an output path inside a missing directory
    WHEN the script runs
    THEN it exits with status 1.
    """
    skills = tmp_path / "skills"
    _write_skill(skills, "a", 400)
    out = tmp_path / "no-such-dir" / "report.md"
    monkeypatch.setattr(sys, "argv", ["t.py", str(skills), "--output", str(out)])

    with pytest.raises(SystemExit) as excinfo:
        runpy.run_path(str(SCRIPTS / "token_usage_tracker.py"), run_name="__main__")

    assert excinfo.value.code == 1
