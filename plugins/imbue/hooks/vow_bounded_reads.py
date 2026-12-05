#!/usr/bin/env python3
"""Vow: Bounded discovery reads (Hard vow, shadow mode by default).

PreToolUse hook triggered on Read/Grep/Glob, and on Bash commands made
only of discovery steps (cat, sed -n, rg, find).  Tracks consecutive
discovery reads in a session-scoped counter file.  When the counter
exceeds the budget (default 15) a warning is emitted in shadow mode
or the tool call is blocked when VOW_SHADOW_MODE=0.

Counter resets are handled by the companion script
``vow_bounded_reads_reset.py`` which fires on Write/Edit/MultiEdit.

Session ID is taken from the stdin JSON ``session_id`` field, with
``CLAUDE_SESSION_ID`` env var as a fallback, and a fixed filename as
the last resort.

Concurrency: read-modify-write on the counter file is serialised with
``fcntl.flock(LOCK_EX)`` so parallel Read calls (Claude Code 2.1.72+
dispatches them concurrently) cannot lose increments.  On platforms
without ``fcntl`` (Windows) the hook degrades gracefully to unlocked
RMW. The resulting small race window is acceptable because the vow
remains an advisory signal there.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import sys
import time
from pathlib import Path
from typing import Callable, NamedTuple

# D-06: the shadow_mode helper is in shared/vow_utils, which is also the
# home of the symlink-safe state primitives (CWE-59 defense).
sys.path.insert(0, str(Path(__file__).parent))
from shared.vow_utils import (  # noqa: E402 - hook script must inject sys.path before importing sibling shared/ module
    SHELL_TOOLS,
    fd_owned_by_us,
    lock_fd,
    read_counter_path,
    secure_open,
    session_id_from,
    shadow_mode_active,
    unlock_fd,
)

# One definition, shared with the other read-budget hook, so the reset
# truncates exactly the file the increment writes.
_counter_path = read_counter_path
_get_session_id = session_id_from


_READ_TOOLS = frozenset({"Read", "Grep", "Glob"}) | SHELL_TOOLS
_BUDGET = 15

# On macOS, Linux and WSL, Claude Code leaves Glob and Grep out of the
# default tool set, and Claude searches with find and grep through Bash
# (code.claude.com/docs/en/tools-reference#glob-tool-behavior). These are
# the shell forms of a Read or a content Grep. The list follows the Bash
# read commands that tools-reference accepts as reading a file.
_SHELL_READERS = frozenset({"cat", "nl", "bat", "batcat", "head", "tail"})
_SHELL_SEARCHERS = frozenset({"rg", "grep", "egrep", "fgrep", "ugrep"})
# Steps that return paths, names or counts rather than file contents.
_SHELL_FREE = frozenset({"cd", "ls", "find", "fd", "tree", "wc", "pwd"})
# Downstream of a discovery step, these trim what it printed.
_SHELL_FILTERS = frozenset(
    {"head", "tail", "sort", "uniq", "wc", "cut", "grep", "rg"} | _SHELL_FREE
)
_PATHS_ONLY_LONG_FLAGS = frozenset(
    {
        "--files",
        "--files-with-matches",
        "--files-without-match",
        "--count",
        "--count-matches",
        "--quiet",
    }
)
_PATHS_ONLY_SHORT_FLAGS = {
    # rg -L follows symlinks; only grep -L lists files without a match.
    "rg": frozenset("lcq"),
    "grep": frozenset("lLcq"),
}
# Short flags that take a value, which may be glued on: in ``rg -tcss`` the
# ``c`` belongs to the type name, not to ``-c``.
_VALUE_SHORT_FLAGS = {
    "rg": frozenset("tTgefmABCjMrE"),
    "grep": frozenset("efmABCdD"),
}
_CONTINUATION_RE = re.compile(r"(?<!\\)((?:\\\\)*)\\\n")
_FIND_EXEC_FLAGS = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
_SEGMENT_OPERATORS = frozenset({"&&", "||", ";", "&", ";;"})
_SED_RANGE = re.compile(r"^(\d+),(\d+)p$")

# .claude/rules/bounded-discovery.md prices discovery by what it pulls into
# context: a Glob and a paths-only Grep return paths and are free, a Read
# of fewer than this many lines is half a read.
_SHORT_READ_LINES = 50

# Issue #580: a counter not touched within this many seconds is treated as
# stale and reset to zero on the next increment. Without this, a counter
# left at count>budget by a prior session (especially the missing-session
# fallback path, which several sessions could otherwise share) would make
# every later Read emit advisory output indefinitely. Within an active
# discovery phase reads happen far more often than the TTL, so a live
# counter is never reset by accident.
_COUNTER_TTL_SECONDS = 8 * 60 * 60

# Calls remembered per session for repeat detection. Oldest drop first, so
# the file stays a few KB however long the session runs.
_MAX_REMEMBERED_CALLS = 64


def _search_weight(program: str, args: list[str]) -> float:
    """Price rg or grep: free when a flag limits it to paths or counts."""
    takes_value = _VALUE_SHORT_FLAGS.get(program, _VALUE_SHORT_FLAGS["grep"])
    paths_only = _PATHS_ONLY_SHORT_FLAGS.get(program, _PATHS_ONLY_SHORT_FLAGS["grep"])
    for arg in args:
        if arg in _PATHS_ONLY_LONG_FLAGS:
            return 0.0
        if not arg.startswith("-") or arg.startswith("--"):
            continue
        for letter in arg[1:]:
            if letter in paths_only:
                return 0.0
            if letter in takes_value:
                break
    return 1.0


def _sed_weight(args: list[str]) -> float | None:
    """Price ``sed -n``: a range under _SHORT_READ_LINES is a targeted read."""
    if "-n" not in args:
        return None
    for arg in args:
        match = _SED_RANGE.match(arg)
        if match:
            first, last = int(match.group(1)), int(match.group(2))
            return 0.5 if last - first + 1 < _SHORT_READ_LINES else 1.0
    return 1.0


def _stage_weight(words: list[str]) -> float | None:
    """Price the first step of a pipeline, or None when it is not discovery."""
    program = words[0].rsplit("/", 1)[-1]
    if program == "find":
        return _find_weight(words[1:])
    if program in _SHELL_FREE:
        return 0.0
    if program in _SHELL_SEARCHERS:
        return _search_weight(program, words[1:])
    if program == "sed":
        return _sed_weight(words[1:])
    return 1.0 if program in _SHELL_READERS else None


def _find_weight(args: list[str]) -> float | None:
    """Price find: free unless -exec runs a command on each match."""
    for index, arg in enumerate(args):
        if arg in _FIND_EXEC_FLAGS:
            executed = [w for w in args[index + 1 :] if w not in {"{}", "+"}]
            return _stage_weight(executed) if executed else None
    return 0.0


def _split_command(command: str) -> list[list[list[str]]] | None:
    """Split a command into segments of pipeline stages of words.

    Tokenizing first keeps an operator inside quotes, such as the ``|`` in
    ``rg 'a|b'``, part of its argument. None means the command cannot be
    judged: it does not parse, opens a subshell, or writes a file.
    """
    # A backslash-newline continues the line. A bare newline ends a command,
    # spaced so it never merges into an operator such as ``&&;``.
    # Only an odd backslash run continues a line: `\\` is a literal one.
    joined = _CONTINUATION_RE.sub(r"\1 ", command).replace("\n", " ; ")
    lexer = shlex.shlex(joined, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        shell_words = list(lexer)
    except ValueError:
        return None
    segments: list[list[list[str]]] = [[[]]]
    index = 0
    while index < len(shell_words):
        shell_word = shell_words[index]
        if shell_word in _SEGMENT_OPERATORS:
            segments.append([[]])
        elif shell_word == "|":
            segments[-1].append([])
        elif shell_word[0] in "<>":
            target = shell_words[index + 1] if index + 1 < len(shell_words) else ""
            if shell_word[0] == ">" and target != "/dev/null":
                return None
            index += 1
        elif shell_word[0] in "()":
            return None
        else:
            segments[-1][-1].append(shell_word)
        index += 1
    return segments


def _bash_read_weight(command: str) -> float | None:
    """Price a shell command as discovery, or None when it does something else.

    Only a command whose every step is discovery is judged. Blocking
    ``cat x && make test`` would stop a build to enforce a read budget, and
    a pipeline that starts with ``git log`` reads no file however it is
    filtered. One call costs at most one read.
    """
    segments = _split_command(command)
    if segments is None:
        return None
    weight = 0.0
    for stages in segments:
        words = stages[0]
        # Leading VAR=value assignments do not name the program.
        while words and "=" in words[0] and not words[0].startswith("-"):
            words = words[1:]
        if not words:
            continue
        stage_weight = _stage_weight(words)
        if stage_weight is None:
            return None
        for downstream in stages[1:]:
            if not downstream or downstream[0] not in _SHELL_FILTERS:
                return None
        weight = max(weight, stage_weight)
    return weight


def _read_weight(tool_name: str, tool_input: object) -> float | None:
    """Return what one call costs against the budget, per bounded-discovery.md.

    Grep defaults to files_with_matches, so only an explicit
    ``output_mode: "content"`` costs a read. ``offset`` without ``limit``
    reads to the end of the file and costs a full read. None means the call
    is not discovery and is not judged at all.
    """
    params = tool_input if isinstance(tool_input, dict) else {}
    if tool_name in SHELL_TOOLS:
        command = params.get("command")
        return _bash_read_weight(command) if isinstance(command, str) else None
    if tool_name == "Glob":
        return 0.0
    if tool_name == "Grep":
        return 1.0 if params.get("output_mode") == "content" else 0.0
    limit = params.get("limit")
    if isinstance(limit, int) and limit < _SHORT_READ_LINES:
        return 0.5
    return 1.0


def _read_state(fd: int) -> tuple[float, bool, list[str]]:
    """Parse the count, the spent escape and the remembered calls from *fd*.

    One read serves all three. An empty, unparseable, or stale file (mtime
    older than _COUNTER_TTL_SECONDS) reads as a fresh phase.
    """
    try:
        os.lseek(fd, 0, os.SEEK_SET)
        raw = os.read(fd, 65536)
    except OSError:
        raw = b""
    try:
        state = json.loads(raw or b"{}")
        count = float(state.get("count", 0))
        escape_used = state.get("escape_used") is True
        seen = [key for key in state.get("seen", []) if isinstance(key, str)]
    except (json.JSONDecodeError, ValueError, TypeError, AttributeError):
        return 0.0, False, []
    try:
        if (time.time() - os.fstat(fd).st_mtime) > _COUNTER_TTL_SECONDS:
            return 0.0, False, []
    except OSError:
        pass
    return count, escape_used, seen


def _write_with_fd(
    fd: int, count: float, escape_used: bool = False, seen: list[str] | None = None
) -> None:
    """Write the state as JSON to an open file descriptor, replacing prior content."""
    state: dict[str, object] = {"count": count}
    if escape_used:
        state["escape_used"] = True
    if seen:
        state["seen"] = seen
    os.lseek(fd, 0, os.SEEK_SET)
    os.ftruncate(fd, 0)
    os.write(fd, json.dumps(state).encode("utf-8"))


# Given the new count, whether the phase's escape is spent, and the calls
# remembered, return the count, escape flag and calls to store.
_Settle = Callable[[float, bool, "list[str]"], "tuple[float, bool, list[str]]"]


def _atomic_increment(
    path: Path, weight: float = 1.0, settle: _Settle | None = None
) -> float:  # noqa: PLR0912 - POSIX flock requires explicit branch per errno value; cannot reduce without losing error granularity
    """Atomically read-modify-write the counter at *path*.

    Returns the new count, *weight* higher than before. *settle*, when
    given, runs between the one read and the one write and decides what is
    stored, so a call is counted, judged and remembered under one lock.
    Uses an exclusive POSIX
    file lock around the RMW so concurrent hook invocations cannot
    lose increments.  On systems without ``fcntl`` (Windows) the lock
    is skipped and the hook degrades to unlocked RMW.

    Returns 0 on any failure: the hook must never crash the agent.
    """
    fd = -1
    try:
        # O_RDWR|O_CREAT (no O_TRUNC) so we can read the current value
        # before overwriting it.  O_NOFOLLOW (via secure_open) refuses a
        # symlinked counter path.  Mode 0o600 keeps the counter
        # private on shared systems.
        fd = secure_open(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            os.fchmod(fd, 0o600)
        except OSError:
            pass
        if not fd_owned_by_us(fd):
            return 0
        lock_fd(fd)
        # Issue #580: discard a counter left over from a prior session. A
        # file untouched past the TTL cannot belong to the current
        # discovery phase, so its count must not bleed forward.
        current, escape_used, seen = _read_state(fd)
        new_count = current + weight
        # A stale counter reads as 0, and its spent escape goes with it.
        stored = (new_count, current > 0 and escape_used, seen)
        if settle is not None:
            stored = settle(*stored)
        try:
            _write_with_fd(fd, *stored)
        except OSError as exc:
            print(
                f"[vow-bounded-reads] WARN: counter write failed: {exc}",
                file=sys.stderr,
            )
            return 0
        return new_count
    except Exception as exc:  # noqa: BLE001 - hook must not crash agent
        print(
            f"[vow-bounded-reads] WARN: counter increment failed: {exc}",
            file=sys.stderr,
        )
        return 0
    finally:
        if fd >= 0:
            unlock_fd(fd)
            try:
                os.close(fd)
            except OSError:
                pass


def _call_key(tool_name: str, tool_input: object) -> str:
    """Return a short digest of the call, stable across dict key order."""
    canonical = json.dumps([tool_name, tool_input], sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


class _Verdict(NamedTuple):
    """How one call is judged, and the state it leaves behind."""

    reads: float
    escape_left: bool
    escape_granted: bool
    denied: bool
    repeated: bool
    stored: tuple[float, bool, list[str]] = (0.0, False, [])


def _judge(
    state: tuple[float, bool, list[str]],
    *,
    weight: float,
    key: str,
    shadow: bool,
) -> _Verdict:
    """Decide one call from the (count, escape spent, seen calls) state.

    A targeted read (under _SHORT_READ_LINES) is allowed up to twice the
    budget: an Edit needs the file read first. It still counts, and past
    twice the budget only one more is allowed per phase, so chunked reads
    cannot walk a tree the budget was meant to bound. A successful Write
    or Edit resets the counter without the spent flag, which returns it.
    """
    count, escape_used, seen = state
    # A free call is judged on 0 and leaves the count where it is.
    judged = count if weight else 0.0
    targeted_spent = judged > 2 * _BUDGET
    escape_left = targeted_spent and not shadow and not escape_used
    escape_granted = escape_left and weight < 1
    denied = (
        judged > _BUDGET
        and not shadow
        and (weight >= 1 or (targeted_spent and not escape_granted))
    )
    repeated = key in seen
    # A denied read read nothing. It is not counted, so a retry does not
    # push the count further from the limit, and not remembered, so its
    # retry is not told to reuse a result that never arrived.
    if not denied and not repeated:
        seen = (seen + [key])[-_MAX_REMEMBERED_CALLS:]
    stored = (count - weight if denied else count, escape_used or escape_granted, seen)
    return _Verdict(judged, escape_left, escape_granted, denied, repeated, stored)


def _is_read_tool(tool_name: str) -> bool:
    """Return True if *tool_name* is a discovery read tool."""
    return tool_name in _READ_TOOLS


def main() -> None:
    """Entry point for the PreToolUse hook."""
    try:
        raw = sys.stdin.read()
        data = json.loads(raw)
    except (json.JSONDecodeError, OSError):
        sys.exit(0)

    try:
        tool_name = data.get("tool_name", "")
        session_id = _get_session_id(data)
        counter_file = _counter_path(session_id)

        if not _is_read_tool(tool_name):
            sys.exit(0)

        tool_input = data.get("tool_input")
        weight = _read_weight(tool_name, tool_input)
        if weight is None:
            sys.exit(0)
        shadow = shadow_mode_active()
        key = _call_key(tool_name, tool_input)
        verdicts: list[_Verdict] = []

        def settle(
            count: float, escape_used: bool, seen: list[str]
        ) -> tuple[float, bool, list[str]]:
            verdicts.append(
                _judge(
                    (count, escape_used, seen), weight=weight, key=key, shadow=shadow
                )
            )
            return verdicts[0].stored

        _atomic_increment(counter_file, weight, settle)
        # A failed read-modify-write never ran settle: allow, say nothing.
        verdict = verdicts[0] if verdicts else _Verdict(0.0, False, False, False, False)
        new_count = verdict.reads
        targeted_spent = new_count > 2 * _BUDGET

        repeat_note = ""
        if verdict.repeated:
            repeat_note = (
                f"This {tool_name} call repeats an earlier identical call in this "
                "discovery phase. Reuse the earlier result. Re-run only if it is "
                "no longer in context or the target changed outside Edit/Write."
            )

        # The budget warning carries the repeat note. With no warning to
        # carry it, the note stands alone, past the budget included.
        reported = verdict.denied or (shadow and new_count > _BUDGET)
        if verdict.escape_granted:
            print(
                json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "PreToolUse",
                            "additionalContext": (
                                "Bounded discovery vow: this short read is the one "
                                "allowed past twice the budget. Edit next. A "
                                "successful Write or Edit resets the count, and "
                                "reads are denied until then."
                            ),
                        }
                    }
                )
            )
            print("[vow-bounded-reads] WARN: escape read granted", file=sys.stderr)
        elif repeat_note and not reported:
            print(
                json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "PreToolUse",
                            "additionalContext": repeat_note,
                        }
                    }
                )
            )
            print("[vow-bounded-reads] WARN: repeated call", file=sys.stderr)
        elif reported:
            decision = "warn" if shadow else "block"
            short_read = (
                "To read the file you are about to edit, pass offset "
                f"and a limit under {_SHORT_READ_LINES}."
            )
            escape = (
                "Targeted reads are spent too. A successful Write or Edit "
                "resets the count. Until then, work from what is in context. "
                "The user can also set VOW_SHADOW_MODE=1."
                if targeted_spent and not verdict.escape_left
                else (
                    f"One short read is left in this phase. {short_read}"
                    if targeted_spent
                    else short_read
                )
            )
            reason = (
                f"Bounded discovery vow: {new_count:g} reads in this discovery phase. "
                f"Budget is {_BUDGET} for open exploration. "
                f"Consider starting implementation. {escape}"
                + (f" {repeat_note}" if repeat_note else "")
                + (
                    " Shadow mode active — will block once VOW_SHADOW_MODE=0."
                    if shadow
                    else ""
                )
            )
            # Issue #580: Claude Code 2.1.178 rejects top-level
            # additionalContext / decision keys with "(root): Invalid
            # input". The valid PreToolUse output nests under
            # hookSpecificOutput with hookEventName, matching the sibling
            # tdd_bdd_gate and vow_no_emoji_commits hooks. Shadow mode
            # injects advisory text via additionalContext (no permission
            # change). Block mode denies the tool call.
            if shadow:
                output: dict[str, dict[str, str]] = {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "additionalContext": reason,
                    }
                }
            else:
                output = {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": reason,
                    }
                }
            print(json.dumps(output))
            print(
                f"[vow-bounded-reads] {decision.upper()}: "
                f"{new_count:g} reads (budget {_BUDGET})",
                file=sys.stderr,
            )

        sys.exit(0)

    except Exception as exc:  # hook must not crash the agent under any circumstance
        print(f"[vow-bounded-reads] internal error: {exc}", file=sys.stderr)
        sys.exit(0)


if __name__ == "__main__":
    main()
