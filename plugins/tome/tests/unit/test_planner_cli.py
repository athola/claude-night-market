"""`python -m tome.scripts.research_planner` classifies and plans in one call.

`/tome:research-session --domain <override>` was advertised and the
research playbook told the session to let the user override the domain, but
``classify(topic)`` took no domain and the playbook's Python blocks named no
command to run them. The override now maps a domain the session or user
picked to that domain's depth, weights and channels.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tome.scripts import domain_classifier
from tome.scripts.domain_classifier import classify
from tome.scripts.research_planner import main, plan

SRC = Path(__file__).resolve().parents[2] / "src"
PLAYBOOK = SRC.parent / "skills" / "research-playbook" / "SKILL.md"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "tome.scripts.research_planner", *args],
        env={"PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        check=False,
    )


def test_override_takes_that_domains_depth_and_weights() -> None:
    topic = "raft consensus leader election under network partitions"
    assert classify(topic).domain == "general"

    result = classify(topic, domain="architecture")

    assert result.domain == "architecture"
    assert result.triz_depth == domain_classifier._TRIZ_DEPTH["architecture"]
    assert result.channel_weights == domain_classifier._CHANNEL_WEIGHTS["architecture"]
    assert result.candidates == []
    # Confidence stays the keyword reading, so the record shows the override.
    assert result.confidence == classify(topic).confidence


def test_override_with_general_is_accepted() -> None:
    assert classify("react hooks", domain="general").domain == "general"


def test_unknown_override_is_refused() -> None:
    with pytest.raises(ValueError, match="Unknown domain"):
        classify("anything", domain="astrology")


def test_cli_prints_classification_and_plan() -> None:
    completed = _run("--topic", "kubernetes deployment pipeline")
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    expected = classify("kubernetes deployment pipeline")
    assert report["classification"] == expected.to_dict()
    assert report["plan"] == plan(expected).to_dict()
    assert report["override"] is False


def test_cli_override_changes_the_plan() -> None:
    completed = _run("--topic", "options pricing", "--domain", "security")
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["override"] is True
    assert report["classification"]["domain"] == "security"
    assert report["plan"]["triz_depth"] == domain_classifier._TRIZ_DEPTH["security"]


def test_cli_rejects_an_unknown_domain() -> None:
    completed = _run("--topic", "x", "--domain", "astrology")
    assert completed.returncode != 0


def test_main_returns_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--topic", "rust memory safety"]) == 0
    assert json.loads(capsys.readouterr().out)["topic"] == "rust memory safety"


def test_playbook_runs_the_command_and_names_the_override() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")
    assert "python3 -m tome.scripts.research_planner --topic" in text
    assert "--domain <domain>" in text
