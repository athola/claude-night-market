"""Tests for the memory-palace Setup hook, ``hooks/setup.sh``.

Feature: Setup hook survives a machine where nothing has been created yet
  As a contributor on a fresh checkout, a CI runner, or a new HOME
  I want the Setup hook to emit its JSON rather than abort
  So that the harness receives a decision instead of silence.

The hook runs under ``/bin/bash`` here on purpose. Stock macOS ships bash
3.2.57, where an unguarded empty-array expansion is an unbound variable
under ``set -u``, and every task-appending block in the maintenance path
sits behind a directory-existence guard over ``${HOME}/.claude``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

HOOK_SCRIPT = Path(__file__).parents[2] / "hooks" / "setup.sh"


def _run(
    trigger: str, home: Path, *, terminator: str = "\n"
) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["CLAUDE_PROJECT_DIR"] = str(home / "project")
    env.pop("CLAUDE_ENV_FILE", None)
    (home / "project").mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        ["/bin/bash", str(HOOK_SCRIPT)],
        input=json.dumps({"trigger": trigger}) + terminator,
        capture_output=True,
        text=True,
        cwd=str(home / "project"),
        env=env,
        timeout=60,
        check=False,
    )


@pytest.mark.unit
@pytest.mark.parametrize("trigger", ["init", "maintenance"])
def test_setup_emits_parseable_json_with_an_empty_home(
    trigger: str, tmp_path: Path
) -> None:
    """Scenario: no knowledge garden exists yet
    Given a HOME with no ``.claude`` tree
    When the Setup hook runs under stock bash 3.2
    Then it exits 0 and stdout parses as the Setup hook schema.
    """
    result = _run(trigger, tmp_path)
    assert result.returncode == 0, (
        f"hook aborted ({result.returncode}): {result.stderr}"
    )
    payload = json.loads(result.stdout)
    assert payload["hookSpecificOutput"]["hookEventName"] == "Setup"
    assert isinstance(payload["hookSpecificOutput"]["additionalContext"], str)


@pytest.mark.unit
def test_maintenance_does_not_report_an_unbound_array(tmp_path: Path) -> None:
    """Scenario: the empty-array abort is the specific regression guarded
    Given a HOME with no ``.claude`` tree
    When the maintenance trigger fires
    Then stderr carries no ``unbound variable`` diagnostic.
    """
    result = _run("maintenance", tmp_path)
    assert "unbound variable" not in result.stderr


@pytest.mark.unit
def test_maintenance_runs_when_the_input_has_no_trailing_newline(
    tmp_path: Path,
) -> None:
    """Scenario: hook input arrives without a final newline.

    Given a maintenance trigger written with no terminator
    When the Setup hook reads it
    Then it runs maintenance, not the init path.
    """
    result = _run("maintenance", tmp_path, terminator="")
    assert result.returncode == 0, result.stderr
    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "maintenance" in context.splitlines()[0]


def _context(result: subprocess.CompletedProcess) -> str:
    assert result.returncode == 0, f"hook aborted: {result.stderr}"
    return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


@pytest.mark.unit
def test_init_completes_a_garden_missing_its_meta_dir(tmp_path: Path) -> None:
    """Scenario: the garden root exists but meta/ does not.

    Writing meta/index.json failed under set -e and the hook printed
    nothing.
    """
    (tmp_path / ".claude" / "knowledge-garden").mkdir(parents=True)
    _context(_run("init", tmp_path))
    assert (tmp_path / ".claude" / "knowledge-garden" / "meta" / "index.json").is_file()


@pytest.mark.unit
def test_maintenance_counts_a_garden_missing_a_category(tmp_path: Path) -> None:
    """Scenario: seeds/ is absent.

    find's nonzero status killed the hook under pipefail.
    """
    garden = tmp_path / ".claude" / "knowledge-garden"
    for name in ("seedlings", "evergreen", "compost", "meta"):
        (garden / name).mkdir(parents=True)
    (garden / "evergreen" / "a.md").write_text("x")
    assert "1 active entries" in _context(_run("maintenance", tmp_path))


@pytest.mark.unit
def test_a_corrupt_index_is_reported_not_called_rebuilt(tmp_path: Path) -> None:
    """Scenario: index.json does not parse.

    jq failed inside an && list, the hook still said "Rebuilt index", and
    a stray .tmp was left behind.
    """
    meta = tmp_path / ".claude" / "knowledge-garden" / "meta"
    meta.mkdir(parents=True)
    (meta / "index.json").write_text("{broken")
    context = _context(_run("maintenance", tmp_path))
    if shutil.which("jq"):
        assert "Rebuilt index" not in context
        assert "rebuild failed" in context
    assert not (meta / "index.json.tmp").exists()


@pytest.mark.unit
def test_init_creates_the_palace_in_a_git_worktree(tmp_path: Path) -> None:
    """Scenario: the project is a linked worktree, where .git is a file."""
    project = tmp_path / "project"
    project.mkdir()
    (project / ".git").write_text("gitdir: /elsewhere/.git/worktrees/project\n")
    _context(_run("init", tmp_path))
    assert (project / ".claude" / "palace").is_dir()


@pytest.mark.unit
def test_maintenance_trigger_is_read_without_jq(tmp_path: Path) -> None:
    """Without jq the trigger stayed "init", so --maintenance never ran."""
    shims = tmp_path / "bin"
    shims.mkdir()
    for tool in (
        "bash",
        "sed",
        "find",
        "wc",
        "tr",
        "date",
        "mkdir",
        "cat",
        "dirname",
        "git",
        "python3",
        "printf",
        "ls",
        "rm",
        "mv",
        "head",
        "grep",
        "readlink",
        "uname",
        "pwd",
        "awk",
        "cut",
        "sort",
    ):
        found = shutil.which(tool)
        if found:
            (shims / tool).symlink_to(found)
    env = os.environ.copy()
    env.update(
        HOME=str(tmp_path),
        CLAUDE_PROJECT_DIR=str(tmp_path / "project"),
        PATH=str(shims),
    )
    env.pop("CLAUDE_ENV_FILE", None)
    (tmp_path / "project").mkdir()
    result = subprocess.run(
        [str(shims / "bash"), str(HOOK_SCRIPT)],
        input=json.dumps({"trigger": "maintenance"}) + "\n",
        capture_output=True,
        text=True,
        cwd=str(tmp_path / "project"),
        env=env,
        timeout=60,
        check=False,
    )
    assert "maintenance" in _context(result).splitlines()[0]


@pytest.mark.unit
def test_an_unreadable_capture_subdirectory_does_not_abort_maintenance(
    tmp_path: Path,
) -> None:
    """Find exits 1 on it, which pipefail turned into a hook with no JSON."""
    locked = tmp_path / ".claude" / "web-captures" / "locked"
    locked.mkdir(parents=True)
    locked.chmod(0)
    try:
        result = _run("maintenance", tmp_path)
    finally:
        locked.chmod(0o755)
    assert result.returncode == 0, result.stderr
    json.loads(result.stdout)


@pytest.mark.unit
def test_maintenance_keeps_old_skill_logs(tmp_path: Path) -> None:
    """Scenario: skill logs are usage evidence, not cache
    Given a skill log last written 200 days ago
    When the maintenance trigger fires
    Then the log is still there.

    The 90-day rotation deleted what pensive skill-review, the
    skill-logs command and sanctum's performance analysis read.
    """
    logs = tmp_path / ".claude" / "skills" / "logs" / "abstract"
    logs.mkdir(parents=True)
    old = logs / "2026-01-01.jsonl"
    old.write_text('{"skill": "x"}\n')
    stamp = time.time() - 200 * 86400
    os.utime(old, (stamp, stamp))

    result = _run("maintenance", tmp_path)

    assert result.returncode == 0, result.stderr
    assert old.exists()


@pytest.mark.unit
def test_an_unreadable_garden_subdirectory_does_not_abort_maintenance(
    tmp_path: Path,
) -> None:
    """Scenario: a category holds a directory find cannot enter.

    find exits 1 on it, and pipefail inside the count substitution ended
    the hook before it printed any JSON. The readable entries still count.
    """
    garden = tmp_path / ".claude" / "knowledge-garden"
    for name in ("seeds", "seedlings", "evergreen", "compost", "meta"):
        (garden / name).mkdir(parents=True)
    (garden / "evergreen" / "a.md").write_text("x")
    locked = garden / "evergreen" / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        context = _context(_run("maintenance", tmp_path))
    finally:
        locked.chmod(0o755)
    assert "1 active entries" in context
