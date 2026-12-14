"""The overseer alert command line, and the opt-in that guards it.

``agents/orchestrator.md`` tells the session to alert the overseer on a
pipeline failure, a rate limit and a completed cycle. The command runs
``scripts/notify.py``. With the default config it would open a GitHub
issue, so these tests pin that it posts nothing unless the environment
sets ``EGREGORE_ALERTS_SEND=1``. A fake ``gh`` on ``PATH`` records
whether it was called.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from notify import SEND_ENV, main

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "notify.py"


@pytest.fixture
def fake_gh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put a ``gh`` on PATH that leaves a marker file and succeeds."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    marker = tmp_path / "gh-called"
    gh = bindir / "gh"
    gh.write_text(f'#!/bin/sh\necho "$@" > "{marker}"\necho https://x/issues/1\n')
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv(SEND_ENV, raising=False)
    return marker


def _argv(tmp_path: Path) -> list[str]:
    return [
        "--config",
        str(tmp_path / "config.json"),
        "--event",
        "pipeline_failure",
        "--item",
        "wrk_001",
        "--step",
        "execute",
    ]


def test_without_the_variable_nothing_is_posted(
    tmp_path: Path, fake_gh: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_argv(tmp_path)) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["sent"] is False
    assert SEND_ENV in report["reason"]
    assert report["title"] == "[egregore] pipeline_failure - wrk_001"
    assert not fake_gh.exists()


def test_with_the_variable_the_issue_is_filed(
    tmp_path: Path,
    fake_gh: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(SEND_ENV, "1")
    assert main(_argv(tmp_path)) == 0
    assert json.loads(capsys.readouterr().out)["sent"] is True
    assert "issue create" in fake_gh.read_text()


def test_a_flag_turned_off_in_config_suppresses_even_when_opted_in(
    tmp_path: Path,
    fake_gh: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "config.json").write_text(
        json.dumps({"alerts": {"on_pipeline_failure": False}})
    )
    monkeypatch.setenv(SEND_ENV, "1")
    assert main(_argv(tmp_path)) == 0
    assert "suppressed" in json.loads(capsys.readouterr().out)["reason"]
    assert not fake_gh.exists()


def test_a_failed_delivery_exits_one(
    tmp_path: Path,
    fake_gh: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (fake_gh.parent / "bin" / "gh").write_text("#!/bin/sh\nexit 1\n")
    monkeypatch.setenv(SEND_ENV, "1")
    assert main(_argv(tmp_path)) == 1
    assert "delivery failed" in json.loads(capsys.readouterr().out)["reason"]


def test_the_script_runs_end_to_end_and_honors_the_opt_in(
    tmp_path: Path, fake_gh: Path
) -> None:
    def run(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *_argv(tmp_path)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )

    dry = run(dict(os.environ))
    assert dry.returncode == 0, dry.stderr
    assert json.loads(dry.stdout)["sent"] is False
    assert not fake_gh.exists()

    sent = run({**os.environ, SEND_ENV: "1"})
    assert sent.returncode == 0, sent.stderr
    assert json.loads(sent.stdout)["sent"] is True
    assert fake_gh.exists()
