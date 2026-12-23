"""Identify the claude session that owns an egregore run.

The watchdog relaunches whenever ``.egregore/pid`` is missing or names a
dead process, and only the watchdog wrote that file. An interactive
``/egregore:summon`` session was invisible to it, so the first tick
started a second session on the same manifest. The SessionStart hook now
records the session that will resume the pipeline.

This runs from a Claude Code hook, so it looks for claude. The watchdog
also accepts a configured agent by name (``names_agent``), but only a
Claude Code session records its own pid this way.

``names_claude`` mirrors the function of the same name in
``watchdog.sh``. The watchdog accepts a recorded pid only by that rule,
so the two must agree or a pid written here is discarded there.

IMPORTANT: Must use Python 3.9 compatible syntax.
"""

from __future__ import annotations

import os
import shutil
import subprocess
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


def record_session_pid(pidfile: Path) -> None:
    """Write this session's claude pid unless a live session owns the file.

    A recorded pid counts only while it names a claude process. After a
    reboot it can name anything, and the watchdog discards it by that rule.
    """
    try:
        recorded = int(pidfile.read_text().strip())
    except (OSError, ValueError):
        recorded = 0
    owner = ps_probe(recorded) if recorded > 0 else None
    if owner is not None and is_claude(*owner[1:]):
        return
    session = find_claude_ancestor(os.getppid())
    if session is None:
        return
    tmp = pidfile.with_name(f"{pidfile.name}.tmp.{os.getpid()}")
    tmp.write_text(f"{session}\n")
    os.replace(tmp, pidfile)
