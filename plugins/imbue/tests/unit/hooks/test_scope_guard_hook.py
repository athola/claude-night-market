# ruff: noqa: D101,D102,D103,D205,D212,E501
"""Tests for the scope-guard UserPromptSubmit hook.

Feature: Scope-guard skips maintenance commands

As a developer running maintenance commands
I want the scope-guard hook to stay silent
So that RED ZONE warnings don't clutter non-feature work.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

HOOK_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent
    / "hooks"
    / "user-prompt-submit.sh"
)


def run_hook(stdin_data: str = "", env_overrides: dict | None = None) -> dict:
    """Run the scope-guard hook with given stdin and return parsed JSON."""
    env = os.environ.copy()
    env["SCOPE_GUARD_CACHE_TTL"] = "0"  # Disable caching for tests
    if env_overrides:
        env.update(env_overrides)

    result = subprocess.run(
        ["bash", str(HOOK_PATH)],
        input=stdin_data,
        capture_output=True,
        text=True,
        timeout=10,
        env=env,
        check=False,
    )
    assert result.returncode == 0, f"Hook failed: {result.stderr}"
    if not result.stdout.strip():
        return {}
    return json.loads(result.stdout)


class TestMaintenanceCommandSkip:
    """Feature: Maintenance commands bypass scope-guard warnings

    As a developer running /reinstall-all-plugins
    I want no scope-guard warning
    So that maintenance isn't cluttered by irrelevant alerts.
    """

    @pytest.mark.unit
    def test_reinstall_all_plugins_skipped(self) -> None:
        """Scenario: /reinstall-all-plugins produces empty context
        Given the user runs /reinstall-all-plugins
        When the hook processes the prompt
        Then additionalContext is empty.
        """
        output = run_hook('{"prompt": "/reinstall-all-plugins"}')
        ctx = output.get("hookSpecificOutput", {}).get("additionalContext", "")
        assert "scope-guard" not in ctx

    @pytest.mark.unit
    def test_update_plugins_skipped(self) -> None:
        """Scenario: /update-plugins produces empty context."""
        output = run_hook('{"prompt": "/update-plugins"}')
        ctx = output.get("hookSpecificOutput", {}).get("additionalContext", "")
        assert "scope-guard" not in ctx

    @pytest.mark.unit
    def test_fix_workflow_skipped(self) -> None:
        """Scenario: /fix-workflow produces empty context."""
        output = run_hook('{"prompt": "/fix-workflow some args"}')
        ctx = output.get("hookSpecificOutput", {}).get("additionalContext", "")
        assert "scope-guard" not in ctx

    @pytest.mark.unit
    def test_commit_msg_skipped(self) -> None:
        """Scenario: /commit-msg produces empty context."""
        output = run_hook('{"prompt": "/commit-msg"}')
        ctx = output.get("hookSpecificOutput", {}).get("additionalContext", "")
        assert "scope-guard" not in ctx

    @pytest.mark.unit
    def test_catchup_skipped(self) -> None:
        """Scenario: /catchup produces empty context."""
        output = run_hook('{"prompt": "/catchup"}')
        ctx = output.get("hookSpecificOutput", {}).get("additionalContext", "")
        assert "scope-guard" not in ctx


class TestCacheLocation:
    """Feature: a test run leaves the caller's own cache alone."""

    @pytest.mark.unit
    def test_the_hook_caches_outside_the_home_directory(self) -> None:
        """Scenario: a test runs the hook with the inherited environment
        Given the environment every imbue test starts with
        When the hook would write its cache
        Then the directory is not the one the installed plugin uses.
        """
        cache_home = Path(os.environ["XDG_CACHE_HOME"])
        assert Path.home() / ".cache" not in (cache_home, *cache_home.parents)


class TestDisableEnvVar:
    """Feature: SCOPE_GUARD_DISABLE bypasses all checks."""

    @pytest.mark.unit
    def test_disabled_produces_empty_context(self) -> None:
        """Scenario: SCOPE_GUARD_DISABLE=1 skips everything
        Given SCOPE_GUARD_DISABLE is set to 1
        When the hook runs
        Then additionalContext is empty.
        """
        output = run_hook(
            '{"prompt": "add a huge feature"}',
            env_overrides={"SCOPE_GUARD_DISABLE": "1"},
        )
        ctx = output.get("hookSpecificOutput", {}).get("additionalContext", "")
        assert ctx == ""


class TestNonMaintenancePrompt:
    """Feature: Non-maintenance prompts still get scope-guard checks."""

    @pytest.mark.unit
    def test_feature_prompt_still_checked(self) -> None:
        """Scenario: A feature prompt still runs the scope-guard check
        Given the user types a feature request
        When the hook processes the prompt
        Then it returns valid JSON (may or may not have warnings).
        """
        output = run_hook('{"prompt": "add a new login feature"}')
        assert "hookSpecificOutput" in output
        assert "hookEventName" in output["hookSpecificOutput"]


IMBUE_ROOT = Path(__file__).resolve().parents[3]


def _aged_branch(tmp_path, base_age_days: int, work_age_days: int) -> dict:
    """Build a repo whose base and first branch commit have these ages.

    Returns the environment to run a script in it with.
    """
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("GIT_", "SCOPE_GUARD_"))
    }
    env.update(SCOPE_GUARD_CACHE_TTL="0", HOME=str(tmp_path))
    git = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]
    now = int(__import__("time").time())

    def dated(days: int) -> dict:
        stamp = f"@{now - days * 86400 - 3600}"
        return {**env, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}

    subprocess.run(
        [*git, "init", "-q", "-b", "master"], cwd=tmp_path, env=env, check=True
    )
    (tmp_path / "a.txt").write_text("a\n")
    subprocess.run([*git, "add", "."], cwd=tmp_path, env=env, check=True)
    subprocess.run(
        [*git, "commit", "-qm", "base"],
        cwd=tmp_path,
        env=dated(base_age_days),
        check=True,
    )
    subprocess.run([*git, "checkout", "-qb", "feat"], cwd=tmp_path, env=env, check=True)
    (tmp_path / "b.txt").write_text("b\n")
    subprocess.run([*git, "add", "."], cwd=tmp_path, env=env, check=True)
    subprocess.run(
        [*git, "commit", "-qm", "work"],
        cwd=tmp_path,
        env=dated(work_age_days),
        check=True,
    )
    return env


def _run_in(tmp_path, env: dict, script: Path, stdin: str, *args: str) -> str:
    result = subprocess.run(
        ["bash", str(script), *args],
        input=stdin,
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=env,
        timeout=20,
        check=False,
    )
    return result.stdout + result.stderr


def _days_line(tmp_path, base_age_days: int, work_age_days: int) -> str:
    """Run the hook on a branch whose base and first commit have these ages."""
    env = _aged_branch(tmp_path, base_age_days, work_age_days)
    return _run_in(tmp_path, env, HOOK_PATH, '{"prompt": "add a new login feature"}')


def test_a_five_day_branch_is_in_the_yellow_zone(tmp_path) -> None:
    """Both day thresholds defaulted to 7, so the yellow arm could never fire."""
    assert "Days: 5 (YELLOW)" in _days_line(tmp_path, 400, 5)


def test_fresh_branch_off_old_base_is_green(tmp_path) -> None:
    """Age came from the merge-base commit, so a new branch off a quiet
    base read RED on its first commit (IMB-13).
    """
    out = _days_line(tmp_path, 400, 0)
    assert "Days:" not in out, out


def test_session_start_reads_fresh_branch_off_old_base_as_green(tmp_path) -> None:
    """session-start.sh carries its own copy of the days-on-branch measure."""
    env = _aged_branch(tmp_path, 400, 0)
    out = _run_in(
        tmp_path, env, IMBUE_ROOT / "hooks" / "session-start.sh", '{"source": "cli"}'
    )
    assert "imbue quick reference" in out, out
    assert "SCOPE-GUARD" not in out, out


def test_pre_pr_check_counts_zero_days_on_fresh_branch_off_old_base(
    tmp_path,
) -> None:
    """pre_pr_scope_check.sh carries a third copy of the days measure."""
    env = _aged_branch(tmp_path, 400, 0)
    out = _run_in(tmp_path, env, IMBUE_ROOT / "scripts" / "pre_pr_scope_check.sh", "")
    days = re.search(r"Days on branch:\s+(?:\x1b\[[0-9;]*m)?\s*(\d+)", out)
    assert days is not None, out
    assert days.group(1) == "0"
    assert "GREEN ZONE" in out, out
