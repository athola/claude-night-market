"""The Iron Law audit runs git itself and gives the validator's verdict.

``validators/iron_law.py`` reads git log output on stdin and starts no
process, which keeps it clean under bandit. ``scripts/iron_law_audit.sh`` is
the one command a session runs: it resolves the base, runs git log with the
validator's own arguments, and exits with the validator's code.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "iron_law_audit.sh"
VALIDATOR = SCRIPT.parents[1] / "validators" / "iron_law.py"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
            "PATH": "/usr/bin:/bin",
            "HOME": str(repo),
        },
    )


def _commit(repo: Path, path: str, message: str) -> None:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"# {message}\n")
    _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, "README.md", "init")
    _git(tmp_path, "checkout", "-q", "-b", "feature")
    return tmp_path


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def test_test_first_branch_passes(repo: Path) -> None:
    _commit(repo, "tests/test_widget.py", "test first")
    _commit(repo, "src/widget.py", "then the code")
    result = _run(repo)
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["verdict"] == "pass"


def test_implementation_first_branch_is_a_violation(repo: Path) -> None:
    _commit(repo, "src/widget.py", "code first")
    _commit(repo, "tests/test_widget.py", "test after")
    result = _run(repo)
    assert result.returncode == 1, result.stdout + result.stderr


def test_the_base_is_found_without_being_named(repo: Path) -> None:
    """With no --base, the merge-base with main is used."""
    _commit(repo, "tests/test_widget.py", "test first")
    _commit(repo, "src/widget.py", "then the code")
    assert _run(repo).returncode == _run(repo, "--base", "main").returncode == 0


def test_an_unknown_base_is_inconclusive_not_a_pass(repo: Path) -> None:
    result = _run(repo, "--base", "no-such-branch")
    assert result.returncode == 2
    assert "no-such-branch" in result.stderr


def test_a_directory_outside_git_is_inconclusive(tmp_path: Path) -> None:
    result = _run(tmp_path)
    assert result.returncode == 2


def test_the_runner_asks_git_for_what_the_validator_parses() -> None:
    """Every argument the validator parses is in the script's git call."""
    spec = importlib.util.spec_from_file_location("_iron_validator", VALIDATOR)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    call = next(
        line
        for line in SCRIPT.read_text().splitlines()
        if "git log" in line and not line.lstrip().startswith("#")
    )
    for arg in module.GIT_LOG_ARGS:
        rendered = arg.replace("--format=", "--format='") + (
            "'" if arg.startswith("--format=") else ""
        )
        assert rendered in call, (arg, call)


def test_an_unknown_argument_is_refused(repo: Path) -> None:
    result = _run(repo, "--bogus")
    assert result.returncode == 2
    assert "usage" in result.stderr
