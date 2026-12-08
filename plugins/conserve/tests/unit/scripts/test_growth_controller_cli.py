"""growth_controller.py command line.

The class tests cover strategy generation. These cover the CLI that turns
an analysis file into printed or JSON strategies.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).parent.parent.parent.parent / "scripts"
_spec = importlib.util.spec_from_file_location(
    "growth_controller_cli_module", SCRIPTS_DIR / "growth_controller.py"
)
assert _spec is not None
assert _spec.loader is not None
controller_module = importlib.util.module_from_spec(_spec)
sys.modules["growth_controller_cli_module"] = controller_module
_spec.loader.exec_module(controller_module)

GrowthController = controller_module.GrowthController
main = controller_module.main

ANALYSIS = {
    "severity": "CRITICAL",
    "urgency": "URGENT",
    "growth_rate": 0.35,
    "controllable_percentage": 75.0,
}


def _run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *flags: str) -> None:
    analysis_file = tmp_path / "analysis.json"
    analysis_file.write_text(json.dumps(ANALYSIS))
    monkeypatch.setattr(
        sys,
        "argv",
        ["growth_controller.py", "--analysis-file", str(analysis_file), *flags],
    )
    main()


@pytest.mark.unit
def test_cli_text_lists_every_control_and_strategy_by_name(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Each automated, manual and preventive entry is printed as name: description.

    GIVEN an analysis file
    WHEN the CLI runs in text mode
    THEN each automated, manual and preventive entry is printed as name: description.
    """
    expected = GrowthController().generate_control_strategies(ANALYSIS, "moderate")

    _run(monkeypatch, tmp_path)

    out = capsys.readouterr().out
    assert "Strategy Type: moderate" in out
    for section in (
        "automated_controls",
        "manual_controls",
        "preventive_strategies",
    ):
        assert expected[section], section
        for entry in expected[section]:
            assert f"  - {entry['name']}: {entry['description']}" in out
    assert "Implementation Plan" not in out


@pytest.mark.unit
def test_cli_strategy_type_flag_reaches_the_controller(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The header names that strategy type.

    GIVEN --strategy-type aggressive
    WHEN the CLI runs
    THEN the header names that strategy type.
    """
    _run(monkeypatch, tmp_path, "--strategy-type", "aggressive")

    assert "Strategy Type: aggressive" in capsys.readouterr().out


@pytest.mark.unit
def test_cli_verbose_adds_implementation_plan_and_monitoring(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The plan phases and monitoring requirements are printed.

    GIVEN --verbose
    WHEN the CLI runs
    THEN the plan phases and monitoring requirements are printed.
    """
    expected = GrowthController().generate_control_strategies(ANALYSIS, "moderate")

    _run(monkeypatch, tmp_path, "--verbose")

    out = capsys.readouterr().out
    assert "Implementation Plan:" in out
    for phase in expected["implementation_plan"]:
        assert f"  {phase}: " in out
    assert "Monitoring: " in out


@pytest.mark.unit
def test_cli_json_output_is_parseable_with_requested_strategy_type(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Stdout is the strategies document and not the text report.

    GIVEN --output-json
    WHEN the CLI runs
    THEN stdout is the strategies document and not the text report.
    """
    _run(monkeypatch, tmp_path, "--output-json", "--strategy-type", "conservative")

    out = capsys.readouterr().out
    parsed = json.loads(out)
    assert parsed["metadata"]["strategy_type"] == "conservative"
    assert parsed["metadata"]["analysis_severity"] == "CRITICAL"


@pytest.mark.unit
def test_cli_raises_when_analysis_file_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """FileNotFoundError propagates to the caller.

    GIVEN an analysis path that does not exist
    WHEN the CLI runs
    THEN FileNotFoundError propagates to the caller.
    """
    monkeypatch.setattr(
        sys,
        "argv",
        ["growth_controller.py", "--analysis-file", str(tmp_path / "absent.json")],
    )

    with pytest.raises(FileNotFoundError):
        main()


@pytest.mark.unit
def test_cli_rejects_unknown_strategy_type(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Argparse exits with status 2.

    GIVEN a strategy type outside the allowed choices
    WHEN the CLI runs
    THEN argparse exits with status 2.
    """
    with pytest.raises(SystemExit) as excinfo:
        _run(monkeypatch, tmp_path, "--strategy-type", "reckless")

    assert excinfo.value.code == 2
