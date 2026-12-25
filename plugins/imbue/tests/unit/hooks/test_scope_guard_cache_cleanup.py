"""The scope-guard hook must not strand its cache temp file.

``user-prompt-submit.sh`` writes each cache file under a temporary name
and renames it into place. A path that does not reach the rename has to
remove the temporary file: the hook runs on every prompt, so one stranded
file per failure adds up at the rate of the failure.

The reproduction replaces a destination with a read-only directory, so
``mv`` fails while the temporary file can still be written. A writable
directory there does not work: ``mv`` moves the file into it and exits 0.
Making the cache directory unwritable would stop the temporary file too
and prove nothing.

The hook runs in a repository the test builds. It only reaches the cache
write when a ``main`` or ``master`` branch resolves, and a CI checkout of
a pull request has neither, so running it in this repository left the
outcome to how the checkout was made.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

HOOK_SCRIPT = Path(__file__).parents[3] / "hooks" / "user-prompt-submit.sh"


def _make_repo(root: Path) -> Path:
    """Build a one-commit repository on ``master`` for the hook to measure."""
    root.mkdir()
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    for args in (
        ["init", "-q"],
        ["checkout", "-q", "-b", "master"],
        ["commit", "-q", "--allow-empty", "-m", "initial"],
    ):
        subprocess.run([*git, *args], cwd=str(root), check=True)
    return root


def _run(cache_home: Path, repo: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["XDG_CACHE_HOME"] = str(cache_home)
    env["SCOPE_GUARD_CACHE_TTL"] = "0"
    return subprocess.run(
        ["bash", str(HOOK_SCRIPT)],
        input='{"session_id": "s1"}\n',
        capture_output=True,
        text=True,
        cwd=str(repo),
        env=env,
        timeout=120,
        check=False,
    )


@pytest.mark.unit
@pytest.mark.skipif(os.geteuid() == 0, reason="root writes through a 0555 directory")
@pytest.mark.parametrize("kind", ["cache", "diff", "announced"])
def test_failed_cache_rename_leaves_no_temp_file(tmp_path: Path, kind: str) -> None:
    """Scenario: the rename into place fails
    Given a cache destination that `mv` cannot overwrite
    When the hook runs
    Then the cache directory holds the same names as before the run.
    """
    cache_home = tmp_path / "cache"
    cache_dir = cache_home / "imbue"
    repo = _make_repo(tmp_path / "repo")

    first = _run(cache_home, repo)
    assert first.returncode == 0, first.stderr
    before = sorted(p.name for p in cache_dir.iterdir())
    (destination,) = cache_dir.glob(f"scope-guard-{kind}-*.txt")

    destination.unlink()
    destination.mkdir()
    destination.chmod(0o555)
    try:
        second = _run(cache_home, repo)
    finally:
        destination.chmod(0o755)
    assert second.returncode == 0, second.stderr

    assert sorted(p.name for p in cache_dir.iterdir()) == before
