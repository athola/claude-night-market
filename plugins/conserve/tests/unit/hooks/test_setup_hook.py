"""Tests for the conserve Setup hook, ``hooks/setup.sh``.

Feature: Setup hook survives a machine where nothing has been created yet
  As a contributor on a fresh checkout, a CI runner, or a new HOME
  I want the Setup hook to emit its JSON rather than abort
  So that the harness receives a decision instead of silence.

Run under ``/bin/bash`` (3.2.57 on stock macOS), which the hook's
``#!/usr/bin/env bash`` resolves to on a stock machine.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK_SCRIPT = Path(__file__).parents[3] / "hooks" / "setup.sh"


def _run(  # noqa: PLR0913 - each keyword sets one part of the hook environment
    trigger: str,
    home: Path,
    *,
    terminator: str = "\n",
    state_path: str | None = None,
    path: str | None = None,
    project: Path | None = None,
) -> subprocess.CompletedProcess:
    project = project or home / "project"
    env = os.environ.copy()
    if path is not None:
        env["PATH"] = path
    env["HOME"] = str(home)
    env["CLAUDE_PROJECT_DIR"] = str(project)
    env.pop("CLAUDE_ENV_FILE", None)
    env.pop("CONSERVE_SESSION_STATE_PATH", None)
    if state_path is not None:
        env["CONSERVE_SESSION_STATE_PATH"] = state_path
    project.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        ["/bin/bash", str(HOOK_SCRIPT)],
        input=json.dumps({"trigger": trigger}) + terminator,
        capture_output=True,
        text=True,
        cwd=str(project),
        env=env,
        timeout=60,
        check=False,
    )


@pytest.mark.unit
@pytest.mark.parametrize("trigger", ["init", "maintenance"])
def test_setup_emits_parseable_json_with_an_empty_home(
    trigger: str, tmp_path: Path
) -> None:
    """Scenario: no conserve state exists yet.

    Given a HOME and project directory with no prior conserve state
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


@pytest.mark.unit
def test_a_sibling_directory_sharing_the_home_prefix_is_not_home(
    tmp_path: Path,
) -> None:
    """`$HOME-other/...` matched the `$HOME*` prefix and was written to.

    Given CONSERVE_SESSION_STATE_PATH under a directory whose name only
    starts with HOME's
    When the Setup hook runs
    Then it warns and writes the default path, not the given one.
    """
    home = tmp_path / "home"
    sibling = tmp_path / "home-other"
    sibling.mkdir()
    target = sibling / "state.md"

    result = _run("init", home, state_path=str(target))

    assert result.returncode == 0, result.stderr
    assert not target.exists()
    assert "escapes allowed dirs" in result.stderr


@pytest.mark.unit
def test_a_state_path_under_home_that_does_not_exist_yet_is_created(
    tmp_path: Path,
) -> None:
    """BSD `readlink -f` on macOS fails for a missing file.

    Given CONSERVE_SESSION_STATE_PATH naming a file not yet created,
    in a directory under HOME
    When the Setup hook runs
    Then it writes the template there and does not warn.
    """
    home = tmp_path / "home"
    target = home / "state.md"

    # /usr/bin first, so macOS runs its BSD readlink, not a GNU one.
    result = _run(
        "init", home, state_path=str(target), path="/usr/bin:/bin:/usr/sbin:/sbin"
    )

    assert result.returncode == 0, result.stderr
    assert "escapes allowed dirs" not in result.stderr
    assert target.is_file()


@pytest.mark.unit
def test_a_dangling_symlink_under_home_pointing_outside_is_not_followed(
    tmp_path: Path,
) -> None:
    """Writing through a dangling link would create its target.

    Given CONSERVE_SESSION_STATE_PATH naming a symlink under HOME whose
    missing target is outside HOME and the project
    When the Setup hook runs
    Then it warns and does not create the target.
    """
    home = tmp_path / "home"
    home.mkdir()
    outside = tmp_path / "outside" / "state.md"
    outside.parent.mkdir()
    link = home / "state.md"
    link.symlink_to(outside)

    result = _run("init", home, state_path=str(link))

    assert result.returncode == 0, result.stderr
    assert "escapes allowed dirs" in result.stderr
    assert not outside.exists()


@pytest.mark.unit
def test_a_state_path_inside_a_symlinked_project_is_accepted(
    tmp_path: Path,
) -> None:
    """The state path is resolved, so the project path must be too.

    Given CLAUDE_PROJECT_DIR reached through a symlink (/tmp to
    /private/tmp) and CONSERVE_SESSION_STATE_PATH inside that project,
    outside HOME
    When the Setup hook runs
    Then it writes the state file there and does not warn.
    """
    real_project = tmp_path / "real-project"
    real_project.mkdir()
    linked_project = tmp_path / "linked-project"
    linked_project.symlink_to(real_project)
    target = linked_project / "state.md"

    result = _run(
        "init", tmp_path / "home", state_path=str(target), project=linked_project
    )

    assert result.returncode == 0, result.stderr
    assert "escapes allowed dirs" not in result.stderr
    assert (real_project / "state.md").is_file()


@pytest.mark.unit
def test_maintenance_trigger_is_read_without_jq(tmp_path: Path) -> None:
    """Without jq the trigger stayed "init", so maintenance never ran."""
    shims = tmp_path / "bin"
    shims.mkdir()
    for tool in (
        "sed",
        "find",
        "wc",
        "tr",
        "date",
        "mkdir",
        "cat",
        "dirname",
        "readlink",
        "pwd",
        "printf",
        "ls",
        "rm",
        "head",
        "grep",
        "uname",
        "awk",
        "cut",
        "sort",
        "python3",
    ):
        found = shutil.which(tool)
        if found:
            (shims / tool).symlink_to(found)
    result = _run("maintenance", tmp_path, path=str(shims))
    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "maintenance" in context.splitlines()[0]


@pytest.mark.unit
def test_a_state_path_in_a_directory_not_yet_created_is_created(
    tmp_path: Path,
) -> None:
    """GNU `readlink -f` accepts a path whose parent is missing.

    Given CONSERVE_SESSION_STATE_PATH under HOME in a directory that does
    not exist yet
    When the Setup hook runs
    Then it creates the directory and the template, and exits 0 rather
    than dying on the redirect under set -e.
    """
    home = tmp_path / "home"
    target = home / "newdir" / "state.md"

    result = _run("init", home, state_path=str(target))

    assert result.returncode == 0, result.stderr
    assert target.is_file()
    json.loads(result.stdout)


@pytest.mark.unit
def test_maintenance_never_writes_through_a_planted_tmp_symlink(
    tmp_path: Path,
) -> None:
    """Nothing produces the continuation audit log, so nothing rotates it.

    Given a 1,200-line continuation-audit.log in the shared tmp dir and
    its .tmp name symlinked to a file the user owns
    When maintenance runs
    Then the symlink target is untouched.
    """
    home = tmp_path / "home"
    shared = tmp_path / "shared-tmp"
    shared.mkdir()
    (shared / "continuation-audit.log").write_text(
        "".join(f"attacker-line {i}\n" for i in range(1200))
    )
    victim = tmp_path / "victim"
    victim.write_text("keep me\n")
    (shared / "continuation-audit.log.tmp").symlink_to(victim)

    env_tmp = os.environ.get("CLAUDE_CODE_TMPDIR")
    os.environ["CLAUDE_CODE_TMPDIR"] = str(shared)
    try:
        result = _run("maintenance", home)
    finally:
        if env_tmp is None:
            os.environ.pop("CLAUDE_CODE_TMPDIR", None)
        else:
            os.environ["CLAUDE_CODE_TMPDIR"] = env_tmp

    assert result.returncode == 0, result.stderr
    assert victim.read_text() == "keep me\n"


@pytest.mark.unit
def test_a_state_path_with_no_directory_part_is_a_file(tmp_path: Path) -> None:
    """A bare filename names a file in the working directory.

    Given CONSERVE_SESSION_STATE_PATH with no slash in it
    When the Setup hook runs from a project under HOME
    Then it exits 0 and writes the template to that file.
    """
    home = tmp_path / "home"

    result = _run("init", home, state_path="state.md")

    assert result.returncode == 0, result.stderr
    assert (home / "project" / "state.md").is_file()
