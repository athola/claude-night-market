"""The watchdog relaunches whichever agent CLI is configured.

Claude Code is the default. ``EGREGORE_AGENT_CMD`` or
``agent.relaunch_command`` in ``.egregore/config.json`` names another
command, which gets the resume prompt as its last argument. A timer's
unit sets only PATH, so the config file is the route that works
unattended.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

WATCHDOG = Path(__file__).resolve().parent.parent / "scripts" / "watchdog.sh"

pytestmark = pytest.mark.skipif(
    shutil.which("jq") is None, reason="watchdog.sh requires jq"
)


def _project(tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(
        json.dumps(
            {
                "project_dir": str(tmp_path),
                "work_items": [{"id": "wrk_001", "status": "active"}],
            }
        )
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    args_file = tmp_path / "args"
    stub = bin_dir / "myagent"
    stub.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" > '{args_file}'\n")
    stub.chmod(0o755)
    env = {
        **os.environ,
        "EGREGORE_DIR": str(egregore_dir),
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
    }
    env.pop("EGREGORE_AGENT_CMD", None)
    return egregore_dir, args_file, env


def _tick(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(WATCHDOG)],
        env=env,
        check=False,
        timeout=30,
        capture_output=True,
        text=True,
    )


def _wait_for(path: Path) -> list[str]:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if path.exists() and path.read_text().strip():
            return path.read_text().splitlines()
        time.sleep(0.05)
    raise AssertionError("the agent stub never ran")


def test_config_names_the_agent_and_its_prompt_comes_last(tmp_path: Path) -> None:
    egregore_dir, args_file, env = _project(tmp_path)
    (egregore_dir / "config.json").write_text(
        json.dumps({"agent": {"relaunch_command": ["myagent", "exec"]}})
    )
    assert _tick(env).returncode == 0
    words = _wait_for(args_file)
    assert words[0] == "exec"
    assert "summon-playbook/SKILL.md" in words[-1]
    assert "Skill(" not in words[-1]


def test_the_environment_wins_over_config(tmp_path: Path) -> None:
    egregore_dir, args_file, env = _project(tmp_path)
    (egregore_dir / "config.json").write_text(
        json.dumps({"agent": {"relaunch_command": ["nosuch-agent"]}})
    )
    env["EGREGORE_AGENT_CMD"] = "myagent run --quiet"
    assert _tick(env).returncode == 0
    assert _wait_for(args_file)[:2] == ["run", "--quiet"]


def test_a_missing_agent_is_named_and_nothing_launches(tmp_path: Path) -> None:
    egregore_dir, args_file, env = _project(tmp_path)
    env["EGREGORE_AGENT_CMD"] = "nosuch-agent"
    assert _tick(env).returncode == 1
    assert "nosuch-agent" in (egregore_dir / "watchdog.log").read_text()
    assert not (egregore_dir / "pid").exists()
    assert not args_file.exists()


def test_a_config_that_does_not_parse_stops_the_relaunch(tmp_path: Path) -> None:
    egregore_dir, args_file, env = _project(tmp_path)
    (egregore_dir / "config.json").write_text("{not json")
    assert _tick(env).returncode == 1
    assert "does not parse" in (egregore_dir / "watchdog.log").read_text()
    assert not args_file.exists()


def test_a_live_configured_agent_is_not_relaunched(tmp_path: Path) -> None:
    egregore_dir, args_file, env = _project(tmp_path)
    sleeper = tmp_path / "bin" / "myagent-session"
    sleeper.write_text("#!/bin/sh\nsleep 30\n")
    sleeper.chmod(0o755)
    proc = subprocess.Popen([str(sleeper)])
    try:
        (egregore_dir / "pid").write_text(f"{proc.pid}\n")
        env["EGREGORE_AGENT_CMD"] = "myagent"
        assert _tick(env).returncode == 0
        time.sleep(0.3)
        assert not args_file.exists()
        assert (egregore_dir / "pid").read_text().strip() == str(proc.pid)
    finally:
        proc.kill()
        proc.wait()
