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
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
import session_identity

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
    named = re.search(r"follow (\S+) to continue", words[-1])
    assert named, words[-1]
    assert Path(named.group(1)).is_file()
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
    log = (egregore_dir / "watchdog.log").read_text()
    assert "config.json" in log
    assert "parse error" in log
    assert not args_file.exists()


@pytest.mark.parametrize(
    "config",
    [
        "",
        "[]",
        '{"agent": "myagent"}',
        '{"agent": {"relaunch_command": "myagent exec"}}',
        '{"agent": {"relaunch_command": ["myagent", 3]}}',
        '{"agent": {"relaunch_command": [""]}}',
        '{"agent": {"relaunch_command": false}}',
    ],
)
def test_a_command_that_is_not_a_list_of_words_starts_nothing(
    tmp_path: Path, config: str
) -> None:
    """A setting that is present and unusable is an error, never Claude."""
    egregore_dir, args_file, env = _project(tmp_path)
    claude = tmp_path / "bin" / "claude"
    claude.write_text((tmp_path / "bin" / "myagent").read_text())
    claude.chmod(0o755)
    (egregore_dir / "config.json").write_text(config)
    assert _tick(env).returncode == 1
    log = (egregore_dir / "watchdog.log").read_text()
    assert "config.json" in log
    assert "list of strings" in log
    assert "Launched" not in log
    assert not args_file.exists()


@pytest.mark.parametrize(
    "config", ['{"agent": null}', '{"agent": {"relaunch_command": null}}', "{}"]
)
def test_null_is_unset_and_keeps_claude(tmp_path: Path, config: str) -> None:
    egregore_dir, args_file, env = _project(tmp_path)
    (tmp_path / "bin" / "myagent").rename(tmp_path / "bin" / "claude")
    (egregore_dir / "config.json").write_text(config)
    assert _tick(env).returncode == 0
    assert _wait_for(args_file)[0] == "-p"


def test_config_words_reach_the_agent_unchanged(tmp_path: Path) -> None:
    """Empty words, spaces, globs, quotes and newlines are one word each."""
    egregore_dir, args_file, env = _project(tmp_path)
    spaced = tmp_path / "bin" / "my agent"
    (tmp_path / "bin" / "myagent").rename(spaced)
    words = ["--system", "", "a  b", "*", "it's $HOME `id`", "one\ntwo", "--go"]
    (egregore_dir / "config.json").write_text(
        json.dumps({"agent": {"relaunch_command": [str(spaced), *words]}})
    )
    assert _tick(env).returncode == 0
    printed = "\n".join(_wait_for(args_file))
    assert printed.startswith("\n".join(words) + "\nEgregore resuming.")


def test_the_environment_command_is_split_like_a_shell_line(tmp_path: Path) -> None:
    """Quotes group words, as they do in EGREGORE_JUDGE_CMD."""
    _, args_file, env = _project(tmp_path)
    env["EGREGORE_AGENT_CMD"] = "myagent --system 'a  b' '' \"it's\" * $(id)"
    assert _tick(env).returncode == 0
    words = _wait_for(args_file)
    assert words[:-1] == ["--system", "a  b", "", "it's", "*", "$(id)"]


def test_an_environment_command_that_cannot_be_split_starts_nothing(
    tmp_path: Path,
) -> None:
    egregore_dir, args_file, env = _project(tmp_path)
    env["EGREGORE_AGENT_CMD"] = "myagent 'unclosed"
    assert _tick(env).returncode == 1
    assert "EGREGORE_AGENT_CMD" in (egregore_dir / "watchdog.log").read_text()
    assert not args_file.exists()


def _long_running_agent(tmp_path: Path) -> Path:
    """Make ``myagent`` record each launch and run until ``_stop``."""
    launches = tmp_path / "launches"
    (tmp_path / "bin" / "myagent").write_text(
        f"#!/bin/sh\necho launched >>'{launches}'\n"
        f"while [ -d '{tmp_path}' ] && [ ! -e '{tmp_path}/stop' ]; do sleep 0.1; done\n"
    )
    return launches


def _stop(tmp_path: Path) -> None:
    (tmp_path / "stop").touch()


@pytest.mark.parametrize(
    "words", [["env", "FOO=1", "myagent"], ["sh", "-c", "myagent; true"], ["myagent"]]
)
def test_a_live_agent_behind_a_launcher_is_not_relaunched(
    tmp_path: Path, words: list[str]
) -> None:
    """The name ps gives is the launcher's or its target's, so it proves nothing.

    A second agent would work on the same manifest and worktree.
    """
    egregore_dir, _, env = _project(tmp_path)
    launches = _long_running_agent(tmp_path)
    (egregore_dir / "config.json").write_text(
        json.dumps({"agent": {"relaunch_command": words}})
    )
    assert _tick(env).returncode == 0
    try:
        _wait_for(launches)
        recorded = (egregore_dir / "pid").read_text()
        assert _tick(env).returncode == 0
        log = (egregore_dir / "watchdog.log").read_text()
        assert log.count("Launched with PID") == 1
        assert (egregore_dir / "pid").read_text() == recorded
    finally:
        _stop(tmp_path)


def test_the_session_hook_computes_the_mark_the_watchdog_wrote(
    tmp_path: Path,
) -> None:
    """The hook leaves a pidfile alone only when both sides agree on the mark."""
    egregore_dir, _, env = _project(tmp_path)
    launches = _long_running_agent(tmp_path)
    env["EGREGORE_AGENT_CMD"] = "myagent"
    assert _tick(env).returncode == 0
    pidfile = egregore_dir / "pid"
    try:
        _wait_for(launches)
        pid, mark = pidfile.read_text().splitlines()
        assert mark
        assert session_identity.start_mark(int(pid)) == mark
    finally:
        _stop(tmp_path)


@pytest.mark.parametrize("recorded", ["{pid}\n", "{pid}\nanother start\n"])
def test_a_reused_pid_is_not_the_agent(tmp_path: Path, recorded: str) -> None:
    """``pipewire`` starts with ``pi``, and is not the agent called pi.

    With no mark only a Claude name counts; with one, only the mark does.
    """
    egregore_dir, args_file, env = _project(tmp_path)
    (tmp_path / "bin" / "myagent").rename(tmp_path / "bin" / "pi")
    env["EGREGORE_AGENT_CMD"] = "pi"
    other = tmp_path / "pipewire"
    shutil.copy(shutil.which("sleep") or "/bin/sleep", other)
    proc = subprocess.Popen([str(other), "60"])
    try:
        (egregore_dir / "pid").write_text(recorded.format(pid=proc.pid))
        assert _tick(env).returncode == 0
        _wait_for(args_file)
        assert "reused" in (egregore_dir / "watchdog.log").read_text()
    finally:
        proc.kill()
        proc.wait()


def test_without_proc_the_mark_is_the_start_time_from_ps(tmp_path: Path) -> None:
    """On macOS, which has no /proc, ps prints the start time in UTC."""
    egregore_dir, _, env = _project(tmp_path)
    launches = _long_running_agent(tmp_path)
    for name, body in {
        "uname": "echo Darwin",
        "ps": 'echo "$TZ $LC_ALL $*" | sed "s/[0-9][0-9]*/N/"',
    }.items():
        stub = tmp_path / "bin" / name
        stub.write_text(f"#!/bin/sh\n{body}\n")
        stub.chmod(0o755)
    env["EGREGORE_AGENT_CMD"] = "env myagent"
    assert _tick(env).returncode == 0
    try:
        _wait_for(launches)
        mark = (egregore_dir / "pid").read_text().splitlines()[1]
        assert mark == "UTC C -p N -o lstart="
        assert _tick(env).returncode == 0
        log = (egregore_dir / "watchdog.log").read_text()
        assert log.count("Launched with PID") == 1
    finally:
        _stop(tmp_path)


def test_an_exported_agent_does_not_reach_the_tests() -> None:
    """A developer who exports the README's variables must not have a test
    start their agent.
    """
    probe = "tests/test_watchdog_agent.py::test_null_is_unset_and_keeps_claude"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--override-ini=addopts=", probe],
        cwd=Path(__file__).resolve().parent.parent,
        env={**os.environ, "EGREGORE_AGENT_CMD": "false"},
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout
