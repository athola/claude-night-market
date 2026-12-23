"""Reversibility scoring: the RS formula and mode routing run as code.

The attune war-room command routes a decision by its Reversibility
Score. These tests pin the formula (sum of five 1-5 dimensions over 25),
the default thresholds, the named profiles the command accepts, and the
``assess`` subcommand that prints the result.
"""

from __future__ import annotations

import json

import pytest
from scripts.war_room import __main__ as cli
from scripts.war_room.reversibility import DIMENSIONS, PROFILES, assess


def _scores(*values: object) -> dict[str, object]:
    return dict(zip(DIMENSIONS, values))


class TestAssess:
    """Feature: five dimension scores become a score, a type and a mode."""

    def test_a_reversible_decision_is_express(self) -> None:
        """GIVEN scores summing to 6 WHEN assessed THEN RS 0.24, Type 2."""
        result = assess(_scores(1, 1, 2, 1, 1))
        assert result["rs"] == 0.24
        assert result["type"] == "Type 2"
        assert result["mode"] == "express"

    def test_a_threshold_value_belongs_to_the_lower_mode(self) -> None:
        """GIVEN RS exactly 0.40 and 0.80 THEN the lower mode is chosen."""
        assert assess(_scores(2, 2, 2, 2, 2))["mode"] == "express"
        result = assess(_scores(4, 4, 4, 4, 4))
        assert result["rs"] == 0.8
        assert result["mode"] == "full_council"
        assert result["type"] == "Type 1A"

    def test_above_full_council_runs_delphi(self) -> None:
        """GIVEN scores summing to 23 THEN RS 0.92 routes to Delphi."""
        result = assess(_scores(5, 5, 5, 4, 4))
        assert result["rs"] == 0.92
        assert result["type"] == "Type 1A+"
        assert result["mode"] == "full_council_delphi"

    def test_lightweight_between_express_and_council(self) -> None:
        """GIVEN RS 0.56 under default THEN lightweight, Type 1B."""
        result = assess(_scores(3, 3, 3, 2, 3))
        assert result["mode"] == "lightweight"
        assert result["type"] == "Type 1B"

    def test_a_profile_moves_the_same_decision(self) -> None:
        """GIVEN RS 0.48 THEN regulated deliberates more and fast less."""
        scores = _scores(3, 2, 3, 2, 2)
        assert assess(scores)["mode"] == "lightweight"
        assert assess(scores, profile="regulated")["mode"] == "full_council"
        assert assess(scores, profile="fast")["mode"] == "express"

    def test_every_profile_orders_its_thresholds(self) -> None:
        """Each profile's thresholds rise express < lightweight < council."""
        for name, t in PROFILES.items():
            assert t["express"] < t["lightweight"] < t["full_council"], name


class TestAssessCommand:
    """Feature: ``python -m scripts.war_room assess`` prints the routing."""

    def test_prints_score_type_and_mode(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN five scores on the command line THEN JSON on stdout."""
        argv = ["assess", "--thresholds", "cautious"]
        for name, value in zip(DIMENSIONS, (3, 3, 3, 2, 2)):
            argv += [f"--{name.replace('_', '-')}", str(value)]
        assert cli.main(argv) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["rs"] == 0.52
        assert out["mode"] == "full_council"
        assert out["profile"] == "cautious"
        assert out["thresholds"] == PROFILES["cautious"]

    def test_an_out_of_range_score_exits_with_usage(self) -> None:
        """GIVEN a dimension scored 7 THEN argparse exits 2."""
        argv = ["assess"]
        for name in DIMENSIONS:
            argv += [f"--{name.replace('_', '-')}", "7"]
        with pytest.raises(SystemExit) as exc:
            cli.main(argv)
        assert exc.value.code == 2
