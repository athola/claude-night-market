#!/usr/bin/env python3
"""Nen Court validator: Iron Law commit-order audit (issue #406).

Graduates "Iron Law (no impl without failing test)" from Soft Vow to
Nen Court.  Audits the first-touch timestamps of implementation files
versus their corresponding test files within a commit range.

Verdict rules:

- ``pass``: every implementation file has a matching test
  committed first (or in the same commit).
- ``violation``: at least one implementation file was committed
  strictly before its test.
- ``inconclusive``: one or more implementation files have no
  matching test in the audited range.

Contract:

    input  (stdin JSON):
      {"commits": [
         {"sha": "...", "ts": <unix-seconds>, "files": ["...", ...]},
         ...
      ]}

    output (stdout JSON):
      {
        "verdict": "pass" | "violation" | "inconclusive",
        "evidence": [
          {"impl_file": "...", "impl_commit": "...", "impl_ts": N,
           "test_file": "..." | null, "test_commit": "..." | null,
           "test_ts": N | null, "reason": "..."},
          ...
        ],
        "recommendation": "..."
      }

    exit code:
      0 = pass, 1 = violation, 2 = inconclusive

    git mode:
      ``git log --reverse --no-renames --format='%x1e%H %ct' --name-only
      <base>..HEAD | iron_law.py --git-log`` reads the commit list from
      git log output, so the audit runs on a real branch without
      hand-written JSON. ``<base>`` is the branch the work forked from:
      ``main`` or ``master``, whichever the repository uses. The validator itself starts no process.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

_TEST_DIR_NAMES = {"tests", "test"}


def _is_test_path(path: str) -> bool:
    """Return True iff *path* looks like a test file."""
    parts = path.split(os.sep) if os.sep in path else path.split("/")
    if any(p in _TEST_DIR_NAMES for p in parts):
        return True
    base = parts[-1] if parts else path
    return base.startswith("test_") or base.endswith("_test.py")


def impl_to_test_paths(impl_path: str) -> list[str]:
    """Return candidate test file paths for an implementation file.

    Returns an empty list for non-Python files or files that already
    look like tests.
    """
    if _is_test_path(impl_path):
        return []
    if not impl_path.endswith(".py"):
        return []
    parts = impl_path.split("/")
    base = parts[-1]
    test_base = f"test_{base}"
    candidates: list[str] = []
    # Mirror src/ -> tests/ (preserving subpath after src/). The part before
    # src/ is the package root: "plugins/p/src/p/x.py" is tested under
    # "plugins/p/tests/", not the repo-root "tests/".
    if "src" in parts:
        idx = parts.index("src")
        root = parts[:idx]
        sub = parts[idx + 1 : -1]
        candidates.append("/".join([*root, "tests", *sub, test_base]))
        candidates.append("/".join([*root, "tests", "unit", *sub, test_base]))
    # A tests/ directory beside the file, or at any ancestor, which is where
    # the package root's tests sit for hooks/ and scripts/ modules.
    for depth in range(len(parts) - 1, -1, -1):
        prefix = parts[:depth]
        candidates.append("/".join([*prefix, "tests", test_base]))
        candidates.append("/".join([*prefix, "tests", "unit", test_base]))
    return list(dict.fromkeys(candidates))


_VIOLATION_ADVICE = (
    "Iron Law: write a failing test BEFORE the implementation. "
    "If the impl-before-test pattern was deliberate (refactor "
    "without behaviour change), document it in the commit "
    "message and re-run the audit."
)
_INCONCLUSIVE_ADVICE = (
    "One or more implementations have no matching test in the "
    "audited commit range.  Either add tests, exclude the "
    "files (config, generated code), or extend the audit "
    "range to include the test commits."
)


def _first_touches(
    commits: list[dict[str, Any]],
) -> tuple[dict[str, tuple[str, int]], dict[str, int]]:
    """Return each file's first-touch (sha, ts) and its commit position.

    Order is chronological by ``ts``, and the sort is stable, so commits
    sharing a ``ts`` keep the order given.
    """
    # Sort defensively in case caller passed unordered commits.
    commits = sorted(commits, key=lambda c: c.get("ts", 0))
    first_touch: dict[str, tuple[str, int]] = {}
    position: dict[str, int] = {}
    for index, c in enumerate(commits):
        sha = str(c.get("sha", ""))
        ts = int(c.get("ts", 0))
        for f in c.get("files", []):
            first_touch.setdefault(f, (sha, ts))
            position.setdefault(f, index)
    return first_touch, position


def _evidence(
    impl: str,
    impl_touch: tuple[str, int],
    test: str | None,
    test_touch: tuple[str, int] | None,
    reason: str,
) -> dict[str, Any]:
    """Return one evidence row of the verdict contract."""
    return {
        "impl_file": impl,
        "impl_commit": impl_touch[0],
        "impl_ts": impl_touch[1],
        "test_file": test,
        "test_commit": test_touch[0] if test_touch else None,
        "test_ts": test_touch[1] if test_touch else None,
        "reason": reason,
    }


def analyze_commit_order(commits: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyse commit ordering for Iron Law compliance.

    *commits* is a list of {"sha", "ts", "files"} dicts.  Order is
    chronological by ``ts``, and commits sharing a ``ts`` keep the order
    given, so two commits made in the same second are still ordered.
    Returns a verdict dict.
    """
    first_touch, position = _first_touches(commits)
    impl_files = [f for f in first_touch if not _is_test_path(f) and f.endswith(".py")]

    violations: list[dict[str, Any]] = []
    inconclusive: list[dict[str, Any]] = []
    for impl in impl_files:
        impl_sha, impl_ts = first_touch[impl]
        candidates = impl_to_test_paths(impl)
        matching_test = next((t for t in candidates if t in first_touch), None)
        if matching_test is None:
            reason = (
                f"no test file found for {impl} in range "
                f"(checked {len(candidates)} candidate paths)"
            )
            inconclusive.append(_evidence(impl, first_touch[impl], None, None, reason))
            continue
        if position[matching_test] > position[impl]:
            test_sha, test_ts = first_touch[matching_test]
            reason = (
                f"impl {impl} ({impl_sha[:8]}@{impl_ts}) committed "
                f"before test {matching_test} ({test_sha[:8]}@{test_ts})"
            )
            violations.append(
                _evidence(
                    impl,
                    first_touch[impl],
                    matching_test,
                    first_touch[matching_test],
                    reason,
                )
            )

    if violations:
        return {
            "verdict": "violation",
            "evidence": violations,
            "recommendation": _VIOLATION_ADVICE,
        }
    if inconclusive:
        return {
            "verdict": "inconclusive",
            "evidence": inconclusive,
            "recommendation": _INCONCLUSIVE_ADVICE,
        }
    return {"verdict": "pass", "evidence": [], "recommendation": ""}


_COMMIT_MARK = "\x1e"

# The git log arguments whose output parse_git_log reads, before the range.
GIT_LOG_ARGS = (
    "log",
    "--reverse",
    "--no-renames",
    "--format=%x1e%H %ct",
    "--name-only",
)


def parse_git_log(text: str) -> list[dict[str, Any]]:
    """Return ``{sha, ts, files}`` records from ``git log`` output.

    *text* is the output of ``git`` with :data:`GIT_LOG_ARGS` and a range.
    ``ts`` is the committer time, the order the commits landed in.
    """
    commits: list[dict[str, Any]] = []
    for block in text.split(_COMMIT_MARK)[1:]:
        lines = [line for line in block.splitlines() if line.strip()]
        sha, ts = lines[0].split()
        commits.append({"sha": sha, "ts": int(ts), "files": lines[1:]})
    return commits


def _finish(result: dict[str, Any]) -> None:
    print(json.dumps(result))
    if result["verdict"] == "pass":
        sys.exit(0)
    if result["verdict"] == "violation":
        sys.exit(1)
    sys.exit(2)


def main(argv: list[str] | None = None) -> None:
    """Entry point: ``--git-log`` reads git log output, otherwise JSON.

    *argv* defaults to no arguments, so a caller importing the module
    gets the stdin contract whatever ``sys.argv`` holds.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--git-log",
        action="store_true",
        help="read git log output (see GIT_LOG_ARGS) on stdin instead of JSON",
    )
    args = parser.parse_args([] if argv is None else argv)
    if args.git_log:
        try:
            commits = parse_git_log(sys.stdin.read())
        except (ValueError, IndexError) as exc:
            _finish(
                {
                    "verdict": "inconclusive",
                    "evidence": [{"error": f"unreadable git log output: {exc}"}],
                    "recommendation": (
                        "Pipe git log --reverse --no-renames "
                        "--format='%x1e%H %ct' --name-only <range>."
                    ),
                }
            )
        if not commits:
            # git writes a bad range to stderr and nothing to stdout, so
            # empty input is a failed log, not a clean branch.
            _finish(
                {
                    "verdict": "inconclusive",
                    "evidence": [{"error": "no commits on stdin"}],
                    "recommendation": (
                        "Check the range: the base branch may not exist, or "
                        "the branch has no commits of its own."
                    ),
                }
            )
        _finish(analyze_commit_order(commits))

    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        print(
            json.dumps(
                {
                    "verdict": "inconclusive",
                    "evidence": [{"error": f"invalid JSON on stdin: {exc}"}],
                    "recommendation": "Send a JSON object with 'commits'.",
                }
            )
        )
        sys.exit(2)

    listed = payload.get("commits")
    if listed is None:
        print(
            json.dumps(
                {
                    "verdict": "inconclusive",
                    "evidence": [{"error": "missing 'commits' key"}],
                    "recommendation": (
                        "Send a JSON object with 'commits': [{sha, ts, files}, ...]."
                    ),
                }
            )
        )
        sys.exit(2)

    _finish(analyze_commit_order(list(listed)))


if __name__ == "__main__":
    main(sys.argv[1:])
