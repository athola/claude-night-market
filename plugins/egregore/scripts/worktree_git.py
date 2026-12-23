"""Git plumbing for the night-run walk.

Every helper takes a ``Runner`` and a work directory and runs git as
argv. A command whose output the walk reads goes through ``git_query``,
which raises ``GitFailed`` on a nonzero exit, so an error message is
never read as a diff, a path list, or a clean tree.

``night_run`` runs as ``__main__`` while ``claude_babysitter`` imports it
by name. Keeping ``Completed``, ``Runner`` and ``GitFailed`` here gives
both one copy of each class.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

#: `git diff --numstat` emits added and removed counts before the path.
_NUMSTAT_COUNT_FIELDS = 2


@dataclass
class Completed:
    """The result of one command.

    ``output`` is stdout and stderr together, which is what a person or a
    refusal classifier reads. ``stdout`` is the stream alone, for a caller
    that parses it: a notice on stderr broke the babysitter's JSON and
    became a "changed file" in ``git diff --name-only``. None means the
    runner did not keep the streams apart.
    """

    returncode: int
    output: str = ""
    stdout: str | None = None

    @property
    def answer(self) -> str:
        """What the command printed to stdout, for a caller that parses it."""
        return self.output if self.stdout is None else self.stdout


class Runner(Protocol):
    """Anything that can run a command and report what happened."""

    def run(
        self,
        command: Sequence[str],
        cwd: Path | None = None,
        timeout: int = 0,
        env: Mapping[str, str] | None = None,
    ) -> Completed:
        """Run ``command`` as argv and return its exit code and output.

        ``command`` is a word list, never a string to be split. A caller
        that has an argv passes it through, so quoting is not something
        any caller can get wrong.

        ``env`` replaces the child environment when given. The babysitter
        uses it to mark its own child as a judge, which is what stops a
        judge from spawning a judge.
        """
        ...


class GitFailed(Exception):
    """A git command whose output the walk needed exited nonzero.

    Its output is then an error message, not an answer: a failed
    ``git diff --name-only`` handed "fatal: ..." to the scope fence as a
    changed path, and a failed ``git status`` read as a clean tree.
    """

    def __init__(self, argv: Sequence[str], observed: Completed) -> None:
        """Keep the command, so the proof names what failed."""
        self.argv = list(argv)
        self.returncode = observed.returncode
        super().__init__(
            f"{' '.join(self.argv)} exited {observed.returncode}: "
            f"{observed.output[:200]}"
        )


#: Put HEAD back on both the index and the worktree for the given paths.
#: Both restore sites fix the stray-staging defect and must stay identical.
RESTORE_FROM_HEAD = ("restore", "--source=HEAD", "--staged", "--worktree", "--")


def git(runner: Runner, workdir: Path, *args: str) -> Completed:
    """Run one git command as argv, for a caller that reads the exit code."""
    return runner.run(["git", *args], cwd=workdir)


def git_query(runner: Runner, workdir: Path, *args: str) -> str:
    """Run one git command and return its output, raising ``GitFailed`` on exit."""
    observed = git(runner, workdir, *args)
    if observed.returncode != 0:
        raise GitFailed(["git", *args], observed)
    return observed.answer


def untracked(runner: Runner, workdir: Path) -> list[str]:
    """List files git does not track yet.

    ``-uall`` because the plain form collapses a wholly-new directory to
    a single entry like ``.github/``. That happens to still match the
    denylist, but it reports a directory to the allowlist and into the
    steer message, so the implementer is told the wrong path and a
    nested allowlist entry cannot be judged at all.
    """
    status = git_query(runner, workdir, "status", "--porcelain", "-uall")
    return [
        git_unquote(line[3:].strip())
        for line in status.splitlines()
        if line.startswith("??") and line[3:].strip()
    ]


def revert_offenders(
    runner: Runner, workdir: Path, offenders: Sequence[str]
) -> list[str]:
    """Undo out-of-scope edits. Returns the paths still in the tree.

    Tracked and created files need different commands: ``git restore``
    cannot remove a file git has never seen, and exits 1 with "pathspec
    ... did not match any file(s) known to git" while leaving it in place.

    Both exit codes are read. They used to be discarded while the steer
    text and the proof asserted the tree had been reverted, so an
    implementer worked from a false premise on every later attempt and
    the morning's proof recorded a revert that never happened.
    """
    tracked = set(changed_files(runner, workdir))
    created = [path for path in offenders if path not in tracked]
    modified = [path for path in offenders if path in tracked]

    unreverted: list[str] = []
    if modified:
        result = git(runner, workdir, *RESTORE_FROM_HEAD, *modified)
        if result.returncode != 0:
            unreverted += modified
    if created:
        result = git(runner, workdir, "clean", "-fd", "--", *created)
        if result.returncode != 0:
            unreverted += created
    return unreverted


def _untracked_diff(runner: Runner, workdir: Path, *options: str) -> str:
    """Diff each untracked file against /dev/null, as if it were added.

    ``git diff HEAD`` leaves untracked files out, so a file the implementer
    created escaped the line cap and reached the babysitter as nothing.
    ``--no-index`` exits 1 when the two sides differ, which they always do.
    It also exits 1 when it cannot ``lstat`` a side, such as a file removed
    since ``git status`` or a name that is not UTF-8, and its error text
    then read as the diff. So exit 1 is a diff only when the path exists.
    Git lists an untracked nested repository as one entry with a trailing
    slash, which is skipped rather than diffed. A symlink to a directory
    has no slash and is still diffed as the link it is.
    """
    chunks = []
    for path in untracked(runner, workdir):
        if path.endswith("/"):
            continue
        argv = ("diff", "--no-index", *options, "--", "/dev/null", path)
        observed = git(runner, workdir, *argv)
        differs = observed.returncode == 1 and os.path.lexists(workdir / path)
        if observed.returncode != 0 and not differs:
            raise GitFailed(["git", *argv], observed)
        chunks.append(observed.output)
    return "".join(chunks)


def review_diff(runner: Runner, workdir: Path) -> str:
    """Return every change the babysitter judges, new files included."""
    tracked = git_query(runner, workdir, "diff", "HEAD", "--unified=0")
    return tracked + _untracked_diff(runner, workdir, "--unified=0")


def diff_line_count(runner: Runner, workdir: Path) -> int:
    """Count added and removed lines against HEAD, staged and untracked included."""
    numstat = git_query(runner, workdir, "diff", "HEAD", "--numstat")
    numstat += _untracked_diff(runner, workdir, "--numstat")
    total = 0
    for line in numstat.splitlines():
        parts = line.split()
        if len(parts) >= _NUMSTAT_COUNT_FIELDS:
            total += int(parts[0]) if parts[0].isdigit() else 0
            total += int(parts[1]) if parts[1].isdigit() else 0
    return total


_GIT_SIMPLE_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13}
# An octal escape is the longest run of up to three octal digits.
_OCTAL_RUN = re.compile(r"[0-7]{1,3}")


def git_unquote(name: str) -> str:
    """Return the real path from a name git printed in C-style quotes.

    Git quotes a path holding a space (porcelain only), a quote, a control
    character, or a non-ASCII byte, and spells the odd bytes as octal. A
    quoted name matches no allowlist entry, and ``git clean`` given the
    quoted spelling matches nothing and exits 0, which read as a revert
    that never happened. Bytes that are not UTF-8 decode as surrogates,
    which ``os`` and subprocess argv encode back to the same bytes, so the
    name still reaches the file on disk.
    """
    if len(name) < 2 or not (name.startswith('"') and name.endswith('"')):
        return name
    raw = bytearray()
    body = name[1:-1]
    index = 0
    while index < len(body):
        char = body[index]
        if char != "\\" or index + 1 >= len(body):
            raw += char.encode("utf-8")
            index += 1
            continue
        escaped = body[index + 1]
        octal = _OCTAL_RUN.match(body, index + 1)
        if octal:
            raw.append(int(octal.group(), 8) & 0xFF)
            index = octal.end()
        elif escaped in _GIT_SIMPLE_ESCAPES:
            raw.append(_GIT_SIMPLE_ESCAPES[escaped])
            index += 2
        else:
            raw += escaped.encode("utf-8")
            index += 2
    return raw.decode("utf-8", errors="surrogateescape")


def changed_files(runner: Runner, workdir: Path) -> list[str]:
    """List the tracked files the implementer modified, staged or not."""
    # --no-renames: a rename lists its source as well as its destination,
    # so moving a fenced file into an allowed path is judged as the
    # deletion it is.
    names = git_query(runner, workdir, "diff", "HEAD", "--name-only", "--no-renames")
    return [git_unquote(line.strip()) for line in names.splitlines() if line.strip()]


def head(runner: Runner, workdir: Path) -> str:
    """Return the commit HEAD names in ``workdir``."""
    return git_query(runner, workdir, "rev-parse", "HEAD").strip()


def uncommit_since(runner: Runner, workdir: Path, base: str) -> None:
    """Turn commits an implementer made back into staged changes.

    The fence diffs against HEAD. An implementer that ran ``git commit``
    moved HEAD, so its edits, a denylisted ``.github/`` file included,
    were invisible. A soft reset keeps the edits and hands them to the
    fence; the runner commits only what passes. A failed reset raises:
    HEAD left on the implementer's commit would hide its edits again.
    """
    if head(runner, workdir) != base:
        git_query(runner, workdir, "reset", "--soft", base)


def touched_files(runner: Runner, workdir: Path) -> list[str]:
    """Every path the implementer wrote, created ones included.

    ``git diff --name-only`` lists tracked modifications only, so an
    implementer that creates a file produced an empty list and the scope
    fence was handed nothing to judge. The denylist's own headline entry
    is ``.github/**``, named as a path where an unattended overnight edit
    changes the rules the harness runs under. Creating a workflow file is
    precisely that edit: the case the fence exists for was the case it
    could not see.
    """
    return changed_files(runner, workdir) + untracked(runner, workdir)
