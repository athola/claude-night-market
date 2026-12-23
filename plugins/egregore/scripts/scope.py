"""Scope enforcement for a night-shift work item.

Two independent checks, in this order:

1. A builtin denylist that no handoff document can relax. These are the
   paths where an unattended overnight edit is unrecoverable or changes
   the rules the harness itself runs under.
2. The handoff's own ``allow_paths``, which bounds an item to the files
   its tasks declared.

The denylist is checked first and separately so that a handoff naming a
denied path is *rejected* rather than obeyed. That ordering is the whole
point: an allowlist that could authorize its own escape hatch is not a
boundary.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

#: Paths no handoff may authorize, as POSIX-style glob patterns matched
#: against the repository-relative path of each changed file.
#:
#: - CI and workflow definitions decide what gates the work at all.
#: - Lockfiles are a supply-chain surface (see
#:   ``Skill(leyline:supply-chain-advisory)``).
#: - The constitution and settings files are the rules the harness runs
#:   under. A loop that can edit its own constraints has none.
#: - Hooks execute on every tool call in every future session.
DENY_PATTERNS = (
    ".github/**",
    "**/uv.lock",
    "**/package-lock.json",
    "**/poetry.lock",
    "**/Cargo.lock",
    "**/yarn.lock",
    "**/pnpm-lock.yaml",
    "**/bun.lock",
    "**/bun.lockb",
    "**/Gemfile.lock",
    "**/go.sum",
    "**/composer.lock",
    # CI and pre-commit config decide what a change must pass, so an
    # unattended run editing them could vote on its own gate.
    "**/.gitlab-ci.yml",
    "**/.pre-commit-config.yaml",
    # Matches at any depth below the repository root. Claude Code
    # reads directory-scoped settings and rules, so a nested `.claude/`
    # is a real control surface and this repo already ships one under
    # `plugins/`. The root-anchored spellings denied
    # `.claude/rules/foo.md` and allowed
    # `plugins/conjure/.claude/rules/evil.md`, which is the same edit
    # one directory down. `**/hooks/**` was already written this way.
    "**/CONSTITUTION.md",
    "**/.claude/settings.json",
    "**/.claude/settings.local.json",
    "**/.claude/rules/**",
    "**/hooks/**",
)


@dataclass(frozen=True)
class ScopeResult:
    """Outcome of a scope check over one set of changed paths.

    Frozen, and the two halves must agree. A pass with violating paths
    and a failure with neither a path nor a reason are both readable as
    the opposite of what happened, and this type is what the night run
    consults before deciding whether to revert a tree.
    """

    ok: bool
    violating: tuple[str, ...] = ()
    reason: str = ""

    def __post_init__(self) -> None:
        """Refuse a result whose two halves disagree."""
        if self.ok and (self.violating or self.reason):
            raise ValueError(
                f"a passing scope check cannot name violations: "
                f"{list(self.violating)} {self.reason!r}"
            )
        if not self.ok and not self.reason:
            raise ValueError("a failing scope check must carry a reason")


def _match_segments(pattern: Sequence[str], target: Sequence[str]) -> bool:
    """Match path segments, where ``**`` spans zero or more segments.

    ``PurePath.match`` is not used here: before Python 3.13 it treats
    ``**`` as a single component, so ``**/uv.lock`` would not match a
    bare ``uv.lock`` and ``.github/**`` would not match a nested file.
    """
    if not pattern:
        return not target
    if pattern[0] == "**":
        if len(pattern) == 1:
            return True
        return any(
            _match_segments(pattern[1:], target[i:]) for i in range(len(target) + 1)
        )
    if not target:
        return False
    if not fnmatch.fnmatchcase(target[0], pattern[0]):
        return False
    return _match_segments(pattern[1:], target[1:])


def is_denied(path: str) -> bool:
    """Return True when ``path`` matches the un-overridable denylist.

    ``removeprefix`` rather than ``lstrip`` because ``lstrip`` strips a
    character set, so ``".github/..."`` would lose its leading dot and
    stop matching the pattern written to catch it.
    """
    target = path.removeprefix("./").split("/")
    return any(_match_segments(pattern.split("/"), target) for pattern in DENY_PATTERNS)


def within(allowed: str, path: str) -> bool:
    """Return True when ``path`` is ``allowed`` or sits beneath it.

    Comparison is segment-wise, so ``plugins/conjure`` does not authorize
    ``plugins/conjure-extra``. A trailing slash on ``allowed`` is treated
    the same as its absence: both mean "this path or anything under it".
    """
    allowed_parts = PurePosixPath(allowed.rstrip("/")).parts
    path_parts = PurePosixPath(path).parts
    return path_parts[: len(allowed_parts)] == allowed_parts


def _normalized_allow(allow_paths: Sequence[str]) -> list[str]:
    """Drop allowlist entries that reach outside the scope they declare.

    A ``..`` segment is never legitimate in a scope allowlist, and
    ``within`` compares segments without resolving one, so an entry of
    ``plugins/conjure/..`` authorized every sibling of conjure while
    reading as a narrower scope than ``plugins``. An entry naming an
    absolute path is refused for the same reason: it is not a path
    inside the tree the gate is fencing.

    Dropping rather than raising, because an allowlist that cannot be
    trusted should only ever narrow the scope. An item whose every
    entry is dropped allows nothing, which is the safe reading. A root
    entry is dropped for the same reason: it would allow every path.
    """
    return [
        entry
        for entry in allow_paths
        if ".." not in PurePosixPath(entry).parts
        and not entry.startswith("/")
        and not names_root(entry)
    ]


def names_root(entry: str) -> bool:
    """Return whether ``entry`` names the repository root, however spelled.

    ``.``, ``./.`` and ``././`` all reduce to no path segments, and
    ``within`` treats an entry of no segments as the parent of every path.
    """
    stripped = entry.strip()
    return stripped == "/" or PurePosixPath(stripped).parts == ()


def check(allow_paths: Sequence[str], changed: Sequence[str]) -> ScopeResult:
    """Check ``changed`` against the denylist, then against ``allow_paths``.

    An empty ``changed`` set is not a violation. A task that produced no
    diff has failed to do its job, which the driver handles as a task
    failure. It has not breached anything.
    """
    denied = [p for p in changed if is_denied(p)]
    if denied:
        return ScopeResult(ok=False, violating=tuple(denied), reason="denylist")

    allowed = _normalized_allow(allow_paths)
    outside = [p for p in changed if not any(within(a, p) for a in allowed if a)]
    if outside:
        return ScopeResult(
            ok=False, violating=tuple(outside), reason="outside_allowlist"
        )

    return ScopeResult(ok=True)


def main(argv: Sequence[str] | None = None) -> int:
    """Check newline-separated paths on stdin against an allowlist."""
    parser = argparse.ArgumentParser(description="Night-shift scope check")
    parser.add_argument(
        "--allow",
        action="append",
        default=[],
        help="An allowed path prefix. Repeatable.",
    )
    args = parser.parse_args(argv)

    changed = [line.strip() for line in sys.stdin if line.strip()]
    result = check(args.allow, changed)
    print(
        json.dumps(
            {
                "ok": result.ok,
                "violating": list(result.violating),
                "reason": result.reason,
            }
        )
    )
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
