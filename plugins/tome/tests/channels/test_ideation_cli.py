"""`python -m tome.channels.ideation` runs the ideate workflow's code steps.

The ideate skill named ``select_methods``, ``rotation_plan`` and
``score_idea`` but no command, so a session had to write its own Python to
reach the methods' reasoning prompts, the rotation, or the novelty cap.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tome.channels import ideation
from tome.channels.ideation import main, rotation_plan, score_idea, select_methods

SRC = Path(__file__).resolve().parents[2] / "src"
SKILL = SRC.parent / "skills" / "ideate" / "SKILL.md"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "tome.channels.ideation", *args],
        env={"PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        check=False,
    )


def _json(*args: str) -> object:
    completed = _run(*args)
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


def test_select_returns_the_methods_with_their_prompts() -> None:
    picked = _json("select", "--n", "4")
    assert picked == select_methods(4)
    assert len({m["category"] for m in picked}) == 4
    assert all(m["prompt"] for m in picked)


def test_select_exclude_rotates_past_used_ids() -> None:
    first = [m["id"] for m in select_methods(3)]
    picked = _json("select", "--n", "3", "--exclude", ",".join(first))
    assert not {m["id"] for m in picked} & set(first)


def test_select_rejects_an_unknown_exclude_id() -> None:
    assert _run("select", "--n", "3", "--exclude", "scamperr").returncode != 0


def test_plan_matches_rotation_plan_and_carries_prompts() -> None:
    passes = _json("plan", "--passes", "2", "--n", "3")
    assert [[m["id"] for m in p] for p in passes] == rotation_plan(2, 3)
    assert all(m["prompt"] for p in passes for m in p)


def test_score_applies_the_novelty_cap() -> None:
    scores = {"novelty": 9, "fit": 8}
    assert _json("score", "--scores", json.dumps(scores)) == score_idea(scores)
    uncapped = _json("score", "--scores", json.dumps(scores), "--novelty-evidence")
    assert uncapped == score_idea(scores, novelty_evidence=True)
    assert uncapped["capped"] is False


def test_score_rejects_a_misspelled_criterion() -> None:
    """score_idea reads a missing criterion as 0, so a typo would score silently."""
    completed = _run("score", "--scores", json.dumps({"novelity": 9}))
    assert completed.returncode != 0
    assert "novelity" in completed.stderr


def test_main_returns_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["select", "--n", "1"]) == 0
    assert (
        json.loads(capsys.readouterr().out)[0]["id"] == ideation.load_methods()[0]["id"]
    )


def test_main_plan_and_score_in_process(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["plan", "--passes", "1", "--n", "2"]) == 0
    assert [m["id"] for m in json.loads(capsys.readouterr().out)[0]] == rotation_plan(
        1, 2
    )[0]
    assert main(["score", "--scores", '{"fit": 10}']) == 0
    assert json.loads(capsys.readouterr().out)["weighted_total"] == 2.0
    with pytest.raises(SystemExit):
        main(["score", "--scores", "[1, 2]"])
    with pytest.raises(SystemExit):
        main(["score", "--scores", "{not json"])
    with pytest.raises(SystemExit):
        main(["select", "--n", "2", "--exclude", "nope"])


def test_skill_names_the_commands() -> None:
    text = SKILL.read_text(encoding="utf-8")
    for sub in ("select --n", "plan --passes", "score --scores"):
        # The catalogue loader imports yaml, which a bare python3 may lack.
        assert (
            f"uv run --no-project --with pyyaml python -m tome.channels.ideation {sub}"
            in text
        ), sub
