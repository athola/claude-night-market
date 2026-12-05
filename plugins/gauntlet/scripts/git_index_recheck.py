"""git pre-commit hook: refuse an agent commit whose index the gauntlet gate never saw.

The PreToolUse gate in precommit_gate.py reads the index before the Bash
command runs. ``git add -A && git commit``, ``git commit -a``,
``--include`` and ``git commit <pathspec>`` change the index inside that
command, so the gate checks one index and git commits another (#1172).
git runs this hook against the index actually being committed (it sets
GIT_INDEX_FILE for the pathspec forms), and the hook compares it with the
one the gate recorded.

It only checks commits made from Claude Code (``CLAUDECODE=1``), in gate
mode, after the gate recorded an index. A human commit from a terminal, or
one made by a script the gate never saw, passes. A record has no expiry:
the gate writes it before the whole command runs, so a long test run ahead
of the ``git add`` would otherwise outlast any window and open the gate.

``--install`` writes ``pre-commit`` in git's hooks directory (``git
rev-parse --git-path hooks``, which follows ``core.hooksPath`` and linked
worktrees) to call this script. An existing hook is left alone, and the line
to add to it is printed. The gate denies a command with two commits: it
records one index, and the first commit consumes the record.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "hooks"))

from precommit_gate import (
    _load_config,
    _precommit_mode,
    consume_gated_index,
    hash_stage_listing,
)

_REFUSAL = (
    "gauntlet: the index changed after the pre-commit gate checked it "
    "(git add in the same command, commit -a, or commit <paths>). Run "
    "git add as a separate command, then git commit on its own, so the "
    "gate sees what is being committed. If nothing changed the index in "
    "this command, the gate's record was left by an earlier commit that "
    "never ran. It is cleared now, so retry the commit."
)


def recheck(repo_root: Path, env: Mapping[str, str]) -> str | None:
    """Return a refusal message, or None when the commit may proceed."""
    if env.get("CLAUDECODE") != "1" or env.get("GAUNTLET_PRECOMMIT_MODE") == "off":
        return None
    gauntlet_dir = repo_root / ".gauntlet"
    if not gauntlet_dir.is_dir():
        return None
    if _precommit_mode(_load_config(gauntlet_dir)) != "gate":
        return None

    gated_hash = consume_gated_index(gauntlet_dir)
    if gated_hash is None:
        return None
    if not gated_hash:
        return _REFUSAL

    try:
        listing = subprocess.run(
            ["git", "ls-files", "--stage"],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (subprocess.CalledProcessError, OSError) as exc:
        return f"gauntlet: could not list the index to recheck it ({exc}). Retry the commit."
    if gated_hash != hash_stage_listing(listing):
        return _REFUSAL
    return None


def _hook_line(script: Path) -> str:
    """Return the hook line that runs *script*, or warns once it is gone.

    The script sits in the versioned plugin cache, and an update deletes
    the old version. ``|| exit 1`` on a missing file then aborted every
    commit in the repository, a person's included, until the hook was
    edited by hand.
    """
    return (
        f'if [ -f "{script}" ]; then python3 "{script}" || exit 1; '
        f"else printf 'gauntlet: %s is gone. Rerun git_index_recheck.py "
        f'--install\\n\' "{script}" >&2; fi'
    )


_HOOK_LINE = _hook_line(Path(__file__).resolve())
# A line that runs this script, not a comment or a user command naming it.
# The whole line must be ours: a user line that chains `&& make lint`
# after the script keeps its own command.
_OLD_HOOK_LINE_RE = re.compile(
    r'^\s*(?:if \[ -f "[^"]*" \]; then )?(?:exec )?(?:\S*/)?python3 '
    r'(?:"[^"]*/|[^"\s]*/)'
    + re.escape(Path(__file__).name)
    + r"\"?(?:\s*\|\|\s*exit 1)?(?:; else printf 'gauntlet: [^;]*; fi)?\s*$"
)


def install(repo_root: Path) -> int:
    """Write the pre-commit hook; 1 when another hook is already there."""
    hooks_dir = subprocess.run(
        ["git", "rev-parse", "--git-path", "hooks"],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    hook = repo_root / hooks_dir / "pre-commit"
    if hook.exists():
        lines = hook.read_text().splitlines()
        if _HOOK_LINE in lines:
            return 0
        # A line an older gauntlet wrote names an older script path, or the
        # unguarded form that aborts every commit once that path is gone.
        ours = [i for i, line in enumerate(lines) if _OLD_HOOK_LINE_RE.search(line)]
        if ours:
            lines[ours[0]] = _HOOK_LINE
            kept = [line for i, line in enumerate(lines) if i not in ours[1:]]
            hook.write_text("\n".join(kept) + "\n")
            return 0
        print(
            f"gauntlet: {hook} already exists. Add this line to it:\n{_HOOK_LINE}",
            file=sys.stderr,
        )
        return 1
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(f"#!/bin/sh\n{_HOOK_LINE}\n")
    hook.chmod(0o755)
    return 0


def main() -> int:
    """Exit nonzero, which makes git abort the commit, on a refusal."""
    if sys.argv[1:] == ["--install"]:
        return install(Path.cwd())
    refusal = recheck(Path.cwd(), os.environ)
    if refusal is None:
        return 0
    print(refusal, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
