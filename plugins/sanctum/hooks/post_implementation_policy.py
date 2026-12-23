#!/usr/bin/env python3
"""Post-implementation policy hook for SessionStart.

Says what this branch looks like, and only when that is worth saying:
the branch is past LARGE_BRANCH_LINES, or it changed lines without
touching a test file. Otherwise it prints nothing, so a fresh or a
small, tested branch costs no context.

The measurement is the one part a session cannot work out for itself.
The practice behind it (run it, paste what it printed) lives in
`Skill(imbue:proof-of-work)`, which the block points at rather than
restates. Review and optimization agents (LIGHTWEIGHT_AGENTS) get
nothing, since they do not land features.
"""

from __future__ import annotations

import json
import re
import subprocess  # nosec B404
import sys
import time
from pathlib import Path

# A branch past this many changed lines has enough at stake to be worth
# naming even when it touches tests.
LARGE_BRANCH_LINES = 500

# Matched on path segments. A substring test counted src/latest_version.py
# and docs/spec.md as test files.
_TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*$|_test\.[^/]*$|\.(spec|test)\.[^/]*$"
)

# git diff --numstat emits added, removed, path per line.
_NUMSTAT_FIELDS = 3

# Agents that get no injection, since they do not land features. Plugin agents arrive
# plugin-scoped (``pensive:code-reviewer``), so main() matches the bare name.
LIGHTWEIGHT_AGENTS = frozenset(
    {
        "code-reviewer",  # Review agents don't implement features
        "architecture-reviewer",
        "rust-auditor",
        "bloat-auditor",
        "context-optimizer",  # Optimization agents don't add features
    }
)

RISK_POLICY = """
## Signals on This Branch

{signals}

A measurement, not a verdict. Before reporting this branch complete
(the practice is in `Skill(imbue:proof-of-work)`):

- [ ] Every claim that something works has command output behind it
- [ ] New behavior has a test, or its absence is explained
- [ ] Docs and tests around the change (`/sanctum:update-docs`,
      `/sanctum:update-tests`) are updated or knowingly left alone
""".strip()


def format_risk_policy(changed_lines: int, *, tests_touched: bool) -> str:
    """Fill the escalated policy with the numbers that triggered it.

    The signal line is the only content here a session cannot
    reconstruct for itself. Advice about evidence is general knowledge;
    "912 lines changed, no test file touched" is a fact about this
    working tree at this moment, and it is what makes the escalation
    legible rather than arbitrary.

    Naming the wrong signal would be worse than naming none, so a large
    branch that does touch tests is told about its size only.
    """
    signals = [f"- {changed_lines} lines changed on this branch"]
    if not tests_touched:
        signals.append("- no test file among them")
    return RISK_POLICY.format(signals="\n".join(signals))


#: Candidate base branches, in the order the merge base is looked for.
#: Remote-tracking names come first: a stale local `master` is common in
#: a long-lived checkout, and it would understate the branch.
_BASE_CANDIDATES = (
    "origin/master",
    "origin/main",
    "master",
    "main",
)


#: Budget for every git call in one measurement together. The SessionStart
#: cap in hooks.json must cover this plus interpreter start-up, which the
#: test suite checks. measure_branch makes up to five calls in sequence. A
#: per-call budget let a slow git spend 4.0s, and the hook is killed at the
#: cap holding an answer it can never report.
_GIT_BUDGET_SECONDS = 0.8


def _git(args: list[str], deadline: float) -> str | None:
    """Run a git command, returning its stdout or None if it cannot answer.

    ``deadline`` is a ``time.monotonic()`` instant shared by the whole
    measurement; once it has passed, git is not asked at all.
    """
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return None
    try:
        result = subprocess.run(  # nosec B603 B607
            ["git", *args],
            capture_output=True,
            text=True,
            timeout=remaining,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout


def _branch_base(deadline: float) -> str | None:
    """Return the commit this branch left, or None if there is no base.

    On the base branch itself the merge base is HEAD, which makes the
    diff below the working tree alone. That is the right answer there:
    no branch work has happened.
    """
    for candidate in _BASE_CANDIDATES:
        base = _git(["merge-base", "HEAD", candidate], deadline)
        if base and base.strip():
            return base.strip()
    return None


def measure_branch() -> tuple[int, bool]:
    """Return the branch's changed-line count and whether tests moved.

    Measured from the point this branch left its base, so committed work
    counts. `git diff HEAD` reads the working tree only, which meant a
    session that had committed its work measured zero and was handed the
    silence the escalation exists to replace. The escalation is
    for branches with something at stake, and committing is not what
    lowers the stakes.

    Reports (0, False) for anything git cannot answer: a directory that
    is not a repository, a missing binary, a slow filesystem. Not knowing
    the size of a change is not evidence that it is large, so the hook
    then says nothing. A clone with no recognizable base branch is
    measured against HEAD, so only its uncommitted changes count.
    """
    deadline = time.monotonic() + _GIT_BUDGET_SECONDS
    base = _branch_base(deadline)
    stdout = _git(["diff", "--numstat", base or "HEAD"], deadline)
    if stdout is None:
        return 0, False

    changed = 0
    tests_touched = False
    for line in stdout.splitlines():
        parts = line.split("\t")
        if len(parts) != _NUMSTAT_FIELDS:
            continue
        added, removed, path = parts
        # Binary files report "-" for both counts.
        changed += sum(int(n) for n in (added, removed) if n.isdigit())
        if _TEST_PATH_RE.search(Path(path).as_posix()):
            tests_touched = True

    return changed, tests_touched


def needs_full_policy(changed_lines: int, *, tests_touched: bool) -> bool:
    """Decide whether this branch has enough at stake for the full text.

    A branch with nothing on it is the case worth naming: no tests have
    been touched there either, and reading that as risk would fire the
    full block on every fresh session, which is the behavior this
    replaces.
    """
    if changed_lines == 0:
        return False
    return changed_lines > LARGE_BRANCH_LINES or not tests_touched


def main() -> None:
    """Inject the branch signals at session start, or nothing.

    Read hook input from stdin to check for agent_type (Claude Code 2.1.2+).
    """
    agent_type = ""
    try:
        input_data = sys.stdin.read().strip()
        if input_data:
            hook_input = json.loads(input_data)
            if isinstance(hook_input, dict):
                agent_type = hook_input.get("agent_type") or ""
    except (OSError, json.JSONDecodeError) as e:
        # Log to stderr for debugging (doesn't break hook output)
        print(f"[DEBUG] Hook input parse failed: {e}", file=sys.stderr)

    if agent_type.rsplit(":", 1)[-1] in LIGHTWEIGHT_AGENTS:
        sys.exit(0)

    changed_lines, tests_touched = measure_branch()
    if not needs_full_policy(changed_lines, tests_touched=tests_touched):
        sys.exit(0)

    output = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": format_risk_policy(
                changed_lines, tests_touched=tests_touched
            ),
        }
    }
    print(json.dumps(output))
    sys.exit(0)


if __name__ == "__main__":
    main()
