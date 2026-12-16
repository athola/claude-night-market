"""Scenario: a tool call working in a different git checkout is named once.

Session 9c69433b ran from one checkout and edited another. Commands,
skills and rules came from the session's checkout, so it read a skill
path that existed only in the installed plugin and guessed at files
that differed between the two trees.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "hooks"))

import checkout_guard
from checkout_guard import git_root, main


@pytest.fixture
def trees(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Two checkouts: a repository and a worktree, whose .git is a file."""
    monkeypatch.setenv("CONSERVE_STATE_DIR", str(tmp_path / "state"))
    main_tree = tmp_path / "repo"
    (main_tree / ".git").mkdir(parents=True)
    (main_tree / "src").mkdir()
    worktree = tmp_path / "repo-cut"
    (worktree / "src").mkdir(parents=True)
    (worktree / ".git").write_text("gitdir: ../repo/.git/worktrees/cut\n")
    return main_tree, worktree


def _run(monkeypatch: pytest.MonkeyPatch, payload: dict[str, object]) -> list[str]:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    printed: list[str] = []
    monkeypatch.setattr("builtins.print", printed.append)
    assert main() == 0
    return printed


@pytest.mark.unit
def test_git_root_accepts_a_worktree_file(trees: tuple[Path, Path]) -> None:
    """A worktree's .git is a file, and it still marks the root."""
    _, worktree = trees
    assert git_root(worktree / "src" / "a.py") == worktree


@pytest.mark.unit
def test_an_edit_in_another_checkout_is_named_once(
    trees: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first edit there gets the note, the next one does not."""
    main_tree, worktree = trees
    payload = {
        "session_id": "s",
        "cwd": str(main_tree),
        "tool_name": "Edit",
        "tool_input": {"file_path": str(worktree / "src" / "a.py")},
    }

    first = _run(monkeypatch, payload)
    again = _run(monkeypatch, payload)

    assert len(first) == 1
    output = json.loads(first[0])["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert str(worktree) in output["additionalContext"]
    assert str(main_tree) in output["additionalContext"]
    assert "permissionDecision" not in output
    assert again == []


@pytest.mark.unit
def test_a_bash_call_that_cds_into_another_checkout_is_named(
    trees: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A leading cd to an absolute path is where the command runs."""
    main_tree, worktree = trees
    payload = {
        "session_id": "s",
        "cwd": str(main_tree),
        "tool_name": "Bash",
        "tool_input": {"command": f"cd {worktree}/src && rg -n x ."},
    }

    assert len(_run(monkeypatch, payload)) == 1


@pytest.mark.unit
@pytest.mark.parametrize(
    ("tool_name", "tool_input"),
    [
        ("Edit", {"file_path": "{main}/src/a.py"}),
        ("Bash", {"command": "cd {main}/src && make test"}),
        ("Bash", {"command": "rg -n x {cut}"}),
        ("Write", {"file_path": "/nonexistent-root/a.py"}),
    ],
)
def test_same_checkout_or_no_target_stays_quiet(
    trees: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    tool_name: str,
    tool_input: dict[str, str],
) -> None:
    """Same tree, no leading cd, or a path outside any checkout says nothing."""
    main_tree, worktree = trees
    filled = {k: v.format(main=main_tree, cut=worktree) for k, v in tool_input.items()}
    payload = {
        "session_id": "s",
        "cwd": str(main_tree),
        "tool_name": tool_name,
        "tool_input": filled,
    }

    assert _run(monkeypatch, payload) == []


@pytest.mark.unit
def test_bad_input_is_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """A hook must never fail the tool call it watches."""
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert checkout_guard.main() == 0
