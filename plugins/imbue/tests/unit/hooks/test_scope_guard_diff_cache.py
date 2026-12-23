"""The prompt hook reuses the branch diff while the tree matches HEAD.

Diffing the merge base against the working tree is most of a cache miss
(0.7 s on a 600-file branch). With no uncommitted change, that diff is
the merge-base-to-HEAD diff, which the pair of commits fixes exactly.
A dirty tree, or a moved HEAD, is diffed again.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from _git_repo import commit_lines, forked_repo, git, git_env

HOOK = Path(__file__).resolve().parents[3] / "hooks" / "user-prompt-submit.sh"
PROMPT = '{"prompt": "add a feature"}\n'


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return forked_repo(tmp_path)


def _run(repo: Path) -> tuple[str, list[str]]:
    """The hook's context, and the git command lines it ran."""
    shims = repo.parent / "shims"
    shims.mkdir(exist_ok=True)
    log = repo.parent / "git.log"
    log.write_text("")
    real = shutil.which("git")
    assert real
    shim = shims / "git"
    shim.write_text(f'#!/bin/sh\necho "$*" >> "{log}"\nexec "{real}" "$@"\n')
    shim.chmod(0o755)
    env = git_env(
        repo.parent,
        XDG_CACHE_HOME=str(repo.parent / "cache"),
        SCOPE_GUARD_CACHE_TTL="0",
        CLAUDE_PLUGIN_ROOT=str(HOOK.parent.parent),
        PATH=f"{shims}{os.pathsep}{os.environ['PATH']}",
    )
    result = subprocess.run(
        ["/bin/bash", str(HOOK)],
        input=PROMPT,
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    context = json.loads(result.stdout).get("hookSpecificOutput", {})
    return context.get("additionalContext", ""), log.read_text().splitlines()


def _numstat_runs(calls: list[str]) -> int:
    return sum(1 for call in calls if "--numstat" in call)


def test_a_clean_tree_reuses_the_diff_of_the_same_commits(repo: Path) -> None:
    commit_lines(repo, "feature.txt", 2500)
    first, calls = _run(repo)
    assert "RED" in first
    assert _numstat_runs(calls) == 1

    again, calls = _run(repo)
    assert "Lines: 2500" in again
    assert _numstat_runs(calls) == 0


def test_an_uncommitted_change_is_measured(repo: Path) -> None:
    commit_lines(repo, "feature.txt", 100)
    first, _ = _run(repo)
    assert "Lines:" not in first

    (repo / "feature.txt").write_text("".join(f"x {i}\n" for i in range(2600)))
    dirty, calls = _run(repo)
    assert _numstat_runs(calls) == 1
    assert "RED" in dirty


def test_a_new_commit_is_measured(repo: Path) -> None:
    commit_lines(repo, "feature.txt", 100)
    _run(repo)
    commit_lines(repo, "more.txt", 2500)
    moved, calls = _run(repo)
    assert _numstat_runs(calls) == 1
    assert "RED" in moved


@pytest.mark.parametrize("runs", [1, 2], ids=["measured", "reused"])
def test_only_added_files_count_as_new(repo: Path, runs: int) -> None:
    """GIVEN a branch that adds 16 files, one binary, and edits one
    WHEN the hook measures it, or reuses the measurement
    THEN 16 are new, and the binary file adds no lines
    """
    commit_lines(repo, "kept.txt", 3)
    git(repo, "branch", "-f", "main")
    (repo / "blob.bin").write_bytes(bytes(range(256)) * 20)
    for n in range(15):
        (repo / f"new{n}.txt").write_text("a\nb\n")
    (repo / "kept.txt").write_text("edited\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "work")
    for _ in range(runs):
        context, calls = _run(repo)
    assert _numstat_runs(calls) == (runs == 1)
    assert "New files: 16 (RED" in context
    cached = next((repo.parent / "cache" / "imbue").glob("scope-guard-diff-*.txt"))
    # 15 files of 2 lines, then 3 lines replaced by 1.
    assert cached.read_text().splitlines()[1] == "34 16"
