"""growth_analyzer.py command line and float-overflow behavior.

The class tests cover normal projections. These cover the CLI that the
context-optimization skill shells out to, and the overflow guards that keep
a runaway growth rate from crashing the projection.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).parent.parent.parent.parent / "scripts"
_spec = importlib.util.spec_from_file_location(
    "growth_analyzer_cli_module", SCRIPTS_DIR / "growth_analyzer.py"
)
assert _spec is not None
assert _spec.loader is not None
analyzer_module = importlib.util.module_from_spec(_spec)
sys.modules["growth_analyzer_cli_module"] = analyzer_module
_spec.loader.exec_module(analyzer_module)

GrowthAnalyzer = analyzer_module.GrowthAnalyzer
main = analyzer_module.main

CRITICAL_CONTEXT = {
    "growth_trend": {"current_usage": 20, "rate": 0.25, "acceleration": 0},
    "content_breakdown": {
        "tool_output": {"growth_rate": 0.30, "growth_contribution": 0.6},
        "chat": {"growth_rate": 0.02, "growth_contribution": 0.4},
    },
}


def _run(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    context: dict,
    *flags: str,
) -> None:
    context_file = tmp_path / "context.json"
    context_file.write_text(json.dumps(context))
    monkeypatch.setattr(
        sys,
        "argv",
        ["growth_analyzer.py", "--context-file", str(context_file), *flags],
    )
    main()


@pytest.mark.unit
def test_overflowing_growth_rate_projects_infinity_instead_of_raising() -> None:
    """The projected usage is infinite and no OverflowError escapes.

    GIVEN a growth rate whose compounding exceeds float range
    WHEN growth is projected
    THEN the projected usage is infinite and no OverflowError escapes.
    """
    projections = GrowthAnalyzer()._project_growth(10, 1e200, 0, turns=5)

    assert projections["5_turns"]["projected_usage"] == float("inf")


@pytest.mark.unit
def test_mecw_estimate_returns_overflow_turn_when_compounding_leaves_float_range() -> (
    None
):
    """The overflow turn is returned instead of looping or raising.

    GIVEN usage so small the first turn stays under the limit but the
    second turn overflows float range
    WHEN the MECW violation turn is estimated with acceleration
    THEN the overflow turn is returned instead of looping or raising.
    """
    turns = GrowthAnalyzer()._estimate_mecw_violation(5e-324, 1e200, 0.01)

    assert turns == 2.0


@pytest.mark.unit
def test_cli_prints_severity_rates_and_projections_as_text(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """It prints the headline fields and each projection line.

    GIVEN a critical-growth context file
    WHEN the CLI runs without flags
    THEN it prints the headline fields and each projection line.
    """
    _run(monkeypatch, tmp_path, CRITICAL_CONTEXT)

    out = capsys.readouterr().out
    assert "Severity: CRITICAL" in out
    assert "Current Usage: 20%" in out
    assert "Growth Rate: 25.00%" in out
    assert "Controllable: 60.0%" in out
    assert "  5_turns:" in out
    assert "  MECW Violation: ~5.0 turns" in out
    assert "Content Breakdown" not in out


@pytest.mark.unit
def test_cli_verbose_adds_content_breakdown_rates(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Each content category is listed with its rate and contribution.

    GIVEN --verbose
    WHEN the CLI runs
    THEN each content category is listed with its rate and contribution.
    """
    _run(monkeypatch, tmp_path, CRITICAL_CONTEXT, "--verbose")

    out = capsys.readouterr().out
    assert "tool_output: 30.00% rate, 60.0% contribution" in out
    assert "chat: 2.00% rate, 40.0% contribution" in out


@pytest.mark.unit
def test_cli_says_violation_never_comes_when_growth_is_sustainable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """It reports that the violation never happens.

    GIVEN growth so slow the MECW limit is not reached in the safety horizon
    WHEN the CLI prints text
    THEN it reports that the violation never happens.
    """
    context = {
        "growth_trend": {"current_usage": 1, "rate": 1e-9, "acceleration": 1e-9},
    }

    _run(monkeypatch, tmp_path, context)

    assert "MECW Violation: Never (growth is sustainable)" in capsys.readouterr().out


@pytest.mark.unit
def test_cli_json_output_is_parseable_and_honors_turns(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Stdout is JSON with projections only up to 10 turns.

    GIVEN --output-json and --turns 10
    WHEN the CLI runs
    THEN stdout is JSON with projections only up to 10 turns.
    """
    _run(monkeypatch, tmp_path, CRITICAL_CONTEXT, "--output-json", "--turns", "10")

    parsed = json.loads(capsys.readouterr().out)
    assert parsed["severity"] == "CRITICAL"
    assert "10_turns" in parsed["projections"]
    assert "20_turns" not in parsed["projections"]


@pytest.mark.unit
def test_cli_raises_when_context_file_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """FileNotFoundError propagates to the caller.

    GIVEN a context path that does not exist
    WHEN the CLI runs
    THEN FileNotFoundError propagates to the caller.
    """
    monkeypatch.setattr(
        sys,
        "argv",
        ["growth_analyzer.py", "--context-file", str(tmp_path / "absent.json")],
    )

    with pytest.raises(FileNotFoundError):
        main()


@pytest.mark.unit
def test_cli_requires_context_file_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    """Argparse exits with status 2.

    GIVEN no --context-file
    WHEN the CLI runs
    THEN argparse exits with status 2.
    """
    monkeypatch.setattr(sys, "argv", ["growth_analyzer.py"])

    with pytest.raises(SystemExit) as excinfo:
        main()

    assert excinfo.value.code == 2
