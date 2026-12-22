"""The watchdog reads ``cooldown_until`` as the UTC instant it is.

``budget.py`` and ``window.record_reset`` write ``cooldown_until`` as a
UTC ISO timestamp. On macOS the watchdog parsed it with ``date -j``, which
reads the wall-clock fields in the local zone and ignores the offset:
under America/Los_Angeles a reset that had already passed still read as
seven hours away, and under Asia/Tokyo a reset an hour ahead read as eight
hours gone, so the watchdog relaunched into the same limit.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import subprocess
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from budget import Budget
from window import record_reset

WATCHDOG = Path(__file__).resolve().parent.parent / "scripts" / "watchdog.sh"


@contextlib.contextmanager
def live_session(tmp_path: Path) -> Iterator[int]:
    """Yield the pid of a running process whose name is ``claude``.

    The watchdog trusts a pid only when ps names it claude, since a pid
    left in the file across a reboot may belong to anything by then.
    """
    fake = tmp_path / "session-bin" / "claude"
    fake.parent.mkdir()
    shutil.copy(shutil.which("sleep") or "/bin/sleep", fake)
    proc = subprocess.Popen([str(fake), "60"])
    try:
        yield proc.pid
    finally:
        proc.kill()
        proc.wait()


pytestmark = pytest.mark.skipif(
    shutil.which("jq") is None, reason="watchdog.sh requires jq"
)


def _run_watchdog(tmp_path: Path, cooldown_until: str, tz: str) -> str:
    """Run one watchdog tick and return its log.

    The pidfile names a live process called ``claude``, so a tick that
    gets past the cooldown check exits at the "session alive" check
    instead of launching anything.
    """
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(
        json.dumps({"work_items": [{"status": "active"}]})
    )
    (egregore_dir / "budget.json").write_text(
        json.dumps({"cooldown_until": cooldown_until})
    )
    with live_session(tmp_path) as pid:
        (egregore_dir / "pid").write_text(str(pid))
        subprocess.run(
            ["bash", str(WATCHDOG)],
            env={
                **os.environ,
                "EGREGORE_DIR": str(egregore_dir),
                "TZ": tz,
                # live_session's copy of sleep stands in for the CLI.
                "PATH": f"{tmp_path / 'session-bin'}{os.pathsep}{os.environ['PATH']}",
            },
            check=True,
            cwd=tmp_path,
        )
    log = egregore_dir / "watchdog.log"
    return log.read_text() if log.exists() else ""


@pytest.mark.parametrize("microseconds", [0, 123456])
def test_a_passed_reset_is_not_a_cooldown_west_of_utc(
    tmp_path: Path, microseconds: int
) -> None:
    """An hour-old reset must not hold the watchdog in Los Angeles."""
    passed = datetime.now(timezone.utc).replace(microsecond=microseconds)
    stamp = (passed - timedelta(hours=1)).isoformat()

    assert "In cooldown" not in _run_watchdog(tmp_path, stamp, "America/Los_Angeles")


@pytest.mark.parametrize("microseconds", [0, 123456])
def test_a_future_reset_is_a_cooldown_east_of_utc(
    tmp_path: Path, microseconds: int
) -> None:
    """A reset an hour ahead must hold the watchdog in Tokyo."""
    now = datetime.now(timezone.utc).replace(microsecond=microseconds)
    stamp = (now + timedelta(hours=1)).isoformat()

    assert "In cooldown" in _run_watchdog(tmp_path, stamp, "Asia/Tokyo")


def test_record_reset_writes_the_resume_instant_in_utc() -> None:
    """The watchdog's UTC reading holds only if every writer emits UTC.

    A reset header can carry any offset; the stored string must not.
    """
    state = Budget()
    reset_at = datetime(2026, 10, 5, 21, 0, tzinfo=timezone(timedelta(hours=9)))

    record_reset(state, reset_at, now=reset_at - timedelta(hours=1))

    assert state.cooldown_until == "2026-10-05T12:00:00+00:00"


@pytest.mark.parametrize("stamp", ["garbage", "2099-13-45T99:00:00+00:00"])
def test_an_unparseable_cooldown_is_an_error_not_an_expired_cooldown(
    tmp_path: Path, stamp: str
) -> None:
    """A cooldown that does not parse stops the tick, like a bad budget.json."""
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(
        json.dumps({"work_items": [{"status": "active"}]})
    )
    (egregore_dir / "budget.json").write_text(json.dumps({"cooldown_until": stamp}))
    # No pidfile: a tick that got past the cooldown would relaunch.
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    claude = fake_bin / "claude"
    claude.write_text(f"#!/bin/sh\ntouch '{tmp_path / 'launched'}'\n")
    claude.chmod(0o755)

    proc = subprocess.run(
        ["bash", str(WATCHDOG)],
        env={
            **os.environ,
            "EGREGORE_DIR": str(egregore_dir),
            "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
        },
        cwd=tmp_path,
        check=False,
    )

    log = (egregore_dir / "watchdog.log").read_text()
    assert proc.returncode == 1
    assert f"cooldown_until '{stamp}' does not parse" in log
    assert "Relaunching" not in log
    assert not (egregore_dir / "pid").exists()


def test_a_reused_pid_is_not_taken_for_a_live_session(tmp_path: Path) -> None:
    """After a reboot the recorded pid can name an unrelated process.

    kill -0 succeeded on it, so the watchdog exited "session alive" on
    every tick and never relaunched.
    """
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(
        json.dumps({"work_items": [{"status": "active"}]})
    )
    (egregore_dir / "pid").write_text(str(os.getpid()))
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    claude = fake_bin / "claude"
    claude.write_text(f"#!/bin/sh\ntouch '{tmp_path / 'launched'}'\n")
    claude.chmod(0o755)

    subprocess.run(
        ["bash", str(WATCHDOG)],
        env={
            **os.environ,
            "EGREGORE_DIR": str(egregore_dir),
            "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
        },
        cwd=tmp_path,
        check=True,
    )

    log = (egregore_dir / "watchdog.log").read_text()
    assert "Relaunching" in log


def test_a_session_behind_an_interpreter_shim_is_taken_for_a_live_session(
    tmp_path: Path,
) -> None:
    """An npm install runs claude as ``node /path/to/claude``.

    ps then reports the interpreter as the command name, and the watchdog
    deleted the live session's pidfile and started a second session in the
    same ``.egregore``.
    """
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(
        json.dumps({"work_items": [{"status": "active"}]})
    )
    shim = tmp_path / "shim-bin" / "claude"
    shim.parent.mkdir()
    shim.write_text("#!/bin/sh\nsleep 60\n")
    shim.chmod(0o755)
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    launcher = fake_bin / "claude"
    launcher.write_text(f"#!/bin/sh\ntouch '{tmp_path / 'launched'}'\n")
    launcher.chmod(0o755)

    session = subprocess.Popen([str(shim)], start_new_session=True)
    try:
        (egregore_dir / "pid").write_text(str(session.pid))
        subprocess.run(
            ["bash", str(WATCHDOG)],
            env={
                **os.environ,
                "EGREGORE_DIR": str(egregore_dir),
                "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
            },
            cwd=tmp_path,
            check=True,
        )
    finally:
        os.killpg(session.pid, signal.SIGKILL)
        session.wait()

    log = egregore_dir / "watchdog.log"
    assert "Relaunching" not in (log.read_text() if log.exists() else "")
    assert (egregore_dir / "pid").exists()
    assert not (tmp_path / "launched").exists()


def _tick_with_session(tmp_path: Path, argv: list[str]) -> tuple[str, str]:
    """Record a process started from ``argv`` as the session, run one tick.

    Returns the session pid and the watchdog log. The relaunch is
    backgrounded, so a marker the launcher writes can land after the tick
    returns; the log and the pidfile are written before it does.
    """
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(
        json.dumps({"work_items": [{"status": "active"}]})
    )
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    launcher = fake_bin / "claude"
    launcher.write_text("#!/bin/sh\n")
    launcher.chmod(0o755)
    session = subprocess.Popen(argv, start_new_session=True)
    try:
        (egregore_dir / "pid").write_text(str(session.pid))
        subprocess.run(
            ["bash", str(WATCHDOG)],
            env={
                **os.environ,
                "EGREGORE_DIR": str(egregore_dir),
                "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
            },
            cwd=tmp_path,
            check=True,
        )
    finally:
        os.killpg(session.pid, signal.SIGKILL)
        session.wait()
    log = egregore_dir / "watchdog.log"
    return str(session.pid), log.read_text() if log.exists() else ""


def test_a_native_install_session_is_taken_for_a_live_session(
    tmp_path: Path,
) -> None:
    """The native installer runs ``~/.local/share/claude/versions/X.Y.Z``.

    ps names that process after its version, so neither the command name
    nor a ``/claude `` substring identified it, and the watchdog deleted a
    live session's pidfile and launched a second one.
    """
    binary = tmp_path / "share" / "claude" / "versions" / "2.1.346"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\nsleep 60\n")
    binary.chmod(0o755)

    pid, log = _tick_with_session(tmp_path, [str(binary)])

    assert "Relaunching" not in log
    assert (tmp_path / ".egregore" / "pid").read_text() == pid


def test_claude_named_later_in_the_arguments_is_not_a_session(
    tmp_path: Path,
) -> None:
    """Only the program and its script operand identify claude.

    A reused pid whose command line merely mentions a claude path in a
    later argument was taken for a live session, so nothing relaunched.
    """
    _, log = _tick_with_session(
        tmp_path, ["sh", "-c", "sleep 60; : /opt/claude x", "ignored"]
    )

    assert "Relaunching" in log
