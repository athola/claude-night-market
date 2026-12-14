"""The orchestrator agent states its loop contract without pressure prose.

`.claude/rules/bounded-autonomy.md` retires rationalization lists and
intensity framing. The orchestrator carried both, wrapped around a real
constraint from dea70b043: between items it writes one line, because a
status report there is how an unattended run stalled. These tests keep
the retired framing out and the constraint, its incident and its exits
in.
"""

from __future__ import annotations

from pathlib import Path

import pytest

AGENT = Path(__file__).resolve().parents[1] / "agents" / "orchestrator.md"

RETIRED = (
    "You Must NOT Stop Early",
    "Mandatory Output Gate",
    "You are rationalizing an early exit",
    "The urge to summarize IS the urge to stop",
    "There is no human. There are no options.",
    "Before you even THINK about finishing",
    "IMMEDIATELY go to step 1",
)

KEPT = (
    "Completed [ID]. Starting [next ID].",
    "dea70b043",
    "`history` array",
    "`/egregore:dismiss`",
    'manifest.py fail <item-id> --reason "<why>"',
    "## Exit Criteria",
)


@pytest.mark.unit
@pytest.mark.parametrize("phrase", RETIRED)
def test_retired_pressure_prose_stays_out(phrase: str) -> None:
    assert phrase not in AGENT.read_text(encoding="utf-8")


@pytest.mark.unit
@pytest.mark.parametrize("phrase", KEPT)
def test_the_loop_contract_survives(phrase: str) -> None:
    assert phrase in AGENT.read_text(encoding="utf-8")
