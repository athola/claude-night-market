"""Identify the claude session that owns an egregore run.

The watchdog relaunches whenever ``.egregore/pid`` is missing or names a
dead process, and only the watchdog wrote that file. An interactive
``/egregore:summon`` session was invisible to it, so the first tick
started a second session on the same manifest. The SessionStart hook now
records the session that will resume the pipeline.

This runs from a Claude Code hook, so it looks for claude and writes the
bare pid. The watchdog adds a second line, the start mark, for the agent
it launched, which may have any name.

``names_claude`` and ``start_mark`` mirror the functions of the same name
in ``watchdog.sh``. The watchdog accepts a recorded pid only by those
rules, so the two must agree or a pid written here is discarded there.

IMPORTANT: Must use Python 3.9 compatible syntax.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

MAX_ANCESTORS = 8

ProcessInfo = tuple[int, str, str]


def ps_probe(pid: int) -> ProcessInfo | None:
    """Return (ppid, comm, args) for a pid, or None when ps cannot.

    ``-ww`` stops ps cutting args at the terminal width, which would hide a
    program behind a long install path.
    """
    ps = shutil.which("ps")
    if ps is None:
        return None
    fields = []
    for column in ("ppid=", "comm=", "args="):
        try:
            completed = subprocess.run(
                [ps, "-ww", "-o", column, "-p", str(pid)],
                capture_output=True,
                text=True,
                timeout=1,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if completed.returncode != 0:
            return None
        fields.append(completed.stdout.strip())
    try:
        return int(fields[0]), fields[1], fields[2]
    except ValueError:
        return None


def start_mark(pid: int) -> str:
    """Return the watchdog's mark for when ``pid`` started, or "" if gone.

    Linux counts clock ticks since boot; elsewhere ps prints the start time.
    """
    if sys.platform.startswith("linux"):
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(errors="replace")
            boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        except OSError:
            return ""
        # Field 22, counted from the ")" that closes the command name.
        return f"{boot} {stat.rpartition(') ')[2].split()[19]}"
    ps = shutil.which("ps")
    if ps is None:
        return ""
    try:
        completed = subprocess.run(
            [ps, "-p", str(pid), "-o", "lstart="],
            capture_output=True,
            text=True,
            timeout=1,
            check=False,
            env={**os.environ, "TZ": "UTC", "LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return completed.stdout.strip()


def names_claude(word: str) -> bool:
    """Report whether a program word is claude.

    A claude basename counts, and so does a binary under claude/versions/,
    where the native installer keeps builds named after their version.
    """
    return os.path.basename(word).startswith("claude") or ("/claude/versions/" in word)


def is_claude(comm: str, args: str) -> bool:
    """Apply the watchdog's test to the program and its first operand.

    An npm install runs ``node /path/to/claude``, so the operand counts. A
    claude path later in the arguments says nothing about the process.
    """
    return any(names_claude(word) for word in [comm, *args.split()[:2]] if word)


def find_claude_ancestor(
    start: int, probe: Callable[[int], ProcessInfo | None] = ps_probe
) -> int | None:
    """Walk up from ``start`` to the first process that is claude."""
    pid = start
    for _ in range(MAX_ANCESTORS):
        info = probe(pid)
        if info is None:
            return None
        ppid, comm, args = info
        if is_claude(comm, args):
            return pid
        if ppid <= 1:
            return None
        pid = ppid
    return None


def _owned_by_live_session(pidfile: Path) -> bool:
    """Apply the watchdog's test to the recorded session.

    A pid with a start mark counts while the mark still matches. A bare pid
    counts only while it names a claude process. After a reboot either can
    name anything, and the watchdog discards it by the same rule.
    """
    try:
        recorded, _, mark = pidfile.read_text().strip().partition("\n")
        pid = int(recorded)
    except (OSError, ValueError):
        return False
    if pid <= 0:
        return False
    if mark:
        return start_mark(pid) == mark.strip()
    owner = ps_probe(pid)
    return owner is not None and is_claude(*owner[1:])


def record_session_pid(pidfile: Path) -> None:
    """Write this session's claude pid unless a live session owns the file."""
    if _owned_by_live_session(pidfile):
        return
    session = find_claude_ancestor(os.getppid())
    if session is None:
        return
    tmp = pidfile.with_name(f"{pidfile.name}.tmp.{os.getpid()}")
    tmp.write_text(f"{session}\n")
    os.replace(tmp, pidfile)
