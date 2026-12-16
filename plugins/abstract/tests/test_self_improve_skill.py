"""Contract for the self-improve skills.

Each assertion anchors on a clause that exists in one passage only, so
deleting that passage turns the test red. The clauses are the ones the
research behind the skill makes load-bearing: grade earlier changes
before adding new ones, edit by delta, and never fix a signal by
changing what measures it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PLUGIN_ROOT.parents[1]
SKILL = PLUGIN_ROOT / "skills" / "self-improve-playbook" / "SKILL.md"
ADAPTER = REPO_ROOT / ".claude" / "skills" / "self-improve" / "SKILL.md"
COMMAND = PLUGIN_ROOT / "commands" / "self-improve.md"


@pytest.fixture(scope="module")
def skill() -> str:
    return SKILL.read_text()


@pytest.mark.parametrize(
    "clause",
    [
        "**Ledger first.**",
        "Revert or rework it before proposing anything new.",
        "**Make deltas.**",
        "arXiv 2510.04618",
        "**Do not move the scale.**",
        "arXiv 2505.22954",
        "**One session is an anecdote.**",
        "**Memory is written through a person.**",
    ],
)
def test_playbook_keeps_each_research_backed_constraint(
    skill: str, clause: str
) -> None:
    """Given the playbook, when its constraints are read, then each one is present."""
    assert clause in skill


def test_playbook_exit_criteria_forbid_moving_the_scale(skill: str) -> None:
    """Given the exit criteria, then one of them rejects silencing a signal."""
    criteria = skill.split("## Exit Criteria", 1)[1]
    assert "edits `self_improve.py` to make a signal disappear" in criteria


def test_playbook_names_the_reflect_workflow_by_its_own_id(skill: str) -> None:
    """Given the loop table, then it routes to the workflow's unique id.

    The command, the skill and the workflow once shared one routing id,
    which hides two of the three from the listing (#1055).
    """
    assert "`abstract:self-improve-reflect` workflow" in skill


def test_command_loads_the_playbook() -> None:
    """Given the command, then it points at the playbook for its constraints."""
    assert "Skill(abstract:self-improve-playbook)" in COMMAND.read_text()


def test_night_market_adapter_checks_settled_battles_first() -> None:
    """Given the repo adapter, then a proposal is checked against past reverts."""
    adapter = ADAPTER.read_text()
    assert "night-market-failure-archaeology" in adapter
    assert "Skill(abstract:self-improve-playbook)" in adapter
