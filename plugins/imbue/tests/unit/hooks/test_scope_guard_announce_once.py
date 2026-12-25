"""The prompt hook announces a scope zone once, not on every prompt.

``user-prompt-submit.sh`` printed "scope-guard: RED ZONE" with the same
numbers on every user prompt. On a long-lived branch that was every
prompt for days, and a line repeated that often stops being read. The
hook now keeps the levels it last announced per session and speaks
again only when a metric crosses a new threshold or the zone changes.
A drop below a threshold re-arms it.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from _git_repo import commit_authored_days_ago, commit_lines, forked_repo, git, git_env

HOOK = Path(__file__).resolve().parents[3] / "hooks" / "user-prompt-submit.sh"
PLUGIN_ROOT = HOOK.parents[1]


def _run(
    repo: Path,
    session: str | None,
    ttl: str = "0",
    prompt: str = "add a feature",
    **env: str,
) -> str:
    payload: dict[str, str] = {"prompt": prompt}
    if session is not None:
        payload["session_id"] = session
    result = subprocess.run(
        ["/bin/bash", str(HOOK)],
        input=json.dumps(payload) + "\n",
        cwd=repo,
        env=git_env(
            repo.parent,
            XDG_CACHE_HOME=str(repo.parent / "cache"),
            SCOPE_GUARD_CACHE_TTL=ttl,
            CLAUDE_PLUGIN_ROOT=str(PLUGIN_ROOT),
            **env,
        ),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


@pytest.fixture
def red_repo(tmp_path: Path) -> Path:
    repo = forked_repo(tmp_path)
    commit_lines(repo, "feature.txt", 2500)
    return repo


@pytest.mark.unit
@pytest.mark.parametrize("ttl", ["0", "600"])
def test_same_numbers_twice_announce_once(red_repo: Path, ttl: str) -> None:
    """Scenario: two prompts in one session over the same branch
    Given a branch in the red zone
    When the hook runs twice for one session
    Then the first prompt carries the banner and the second is silent,
    whether the second run measures again or reads the cache.
    """
    assert "RED ZONE" in _run(red_repo, "s1", ttl)
    assert _run(red_repo, "s1", ttl) == ""


@pytest.mark.unit
def test_a_cached_silence_is_not_replayed_to_another_session(
    red_repo: Path,
) -> None:
    """The cache holds the measurement, never one session's decision."""
    assert "RED ZONE" in _run(red_repo, "s1", "600")
    assert _run(red_repo, "s1", "600") == ""
    assert "RED ZONE" in _run(red_repo, "s2", "600")


@pytest.mark.unit
def test_a_newly_crossed_threshold_announces_again(tmp_path: Path) -> None:
    """Scenario: the zone is already red and another metric crosses
    Given a branch red on lines alone, already announced
    When a commit count crosses its red threshold
    Then the next prompt announces again.
    """
    repo = forked_repo(tmp_path)
    commit_lines(repo, "feature.txt", 2500)
    assert "RED ZONE" in _run(repo, "s1", SCOPE_GUARD_RED_COMMITS="3")
    assert _run(repo, "s1", SCOPE_GUARD_RED_COMMITS="3") == ""
    for n in range(3):
        commit_lines(repo, f"more{n}.txt", 1)
    context = _run(repo, "s1", SCOPE_GUARD_RED_COMMITS="3")
    assert "Commits:" in context
    assert "RED" in context


@pytest.mark.unit
def test_a_drop_re_arms_the_threshold(tmp_path: Path) -> None:
    """Back under the threshold and over it again is a new crossing."""
    repo = forked_repo(tmp_path)
    commit_lines(repo, "feature.txt", 2500)
    assert "RED ZONE" in _run(repo, "s1")
    git(repo, "reset", "-q", "--hard", "HEAD~1")
    assert _run(repo, "s1") == ""
    commit_lines(repo, "feature.txt", 2500)
    assert "RED ZONE" in _run(repo, "s1")


@pytest.mark.unit
def test_without_a_session_every_prompt_is_announced(red_repo: Path) -> None:
    """No session id means nothing to remember the announcement by."""
    assert "RED ZONE" in _run(red_repo, None)
    assert "RED ZONE" in _run(red_repo, None)


@pytest.mark.unit
def test_a_session_id_quoted_in_the_prompt_is_not_the_session(red_repo: Path) -> None:
    """The hook reads the payload with a pattern, not a JSON parser."""
    prompt = 'why is "session_id": "s1" in the payload?'
    assert "RED ZONE" in _run(red_repo, None, prompt=prompt)
    assert "RED ZONE" in _run(red_repo, None, prompt=prompt)


@pytest.mark.unit
def test_a_cache_in_another_layout_is_measured_again(red_repo: Path) -> None:
    assert "RED ZONE" in _run(red_repo, "s1", "600")
    (cache,) = (red_repo.parent / "cache" / "imbue").glob("scope-guard-cache-*.txt")
    cache.write_text("lines=0 commits=0 days=0 files=0 zone=0\n\n")
    assert "RED ZONE" in _run(red_repo, "s2", "600")


@pytest.mark.unit
@pytest.mark.parametrize("measured_at", ["", "yesterday", "12", "99999999999"])
def test_a_cache_with_no_usable_time_is_measured_again(
    red_repo: Path, measured_at: str
) -> None:
    """The first line says when; only a recent one may be replayed.

    A time still to come means the clock was set back since.
    """
    _run(red_repo, "s1", "600")
    (cache,) = (red_repo.parent / "cache" / "imbue").glob("scope-guard-cache-*.txt")
    _, *rest = cache.read_text().splitlines()
    cache.write_text("\n".join([measured_at, rest[0], "STALE"]) + "\n")
    assert "RED ZONE" in _run(red_repo, "s2", "600")


@pytest.mark.unit
@pytest.mark.parametrize("prompt", ["/STATUS", "  /imbue:Catchup now"])
def test_a_maintenance_command_is_skipped_in_any_case(
    red_repo: Path, prompt: str
) -> None:
    assert _run(red_repo, "s1", prompt=prompt) == ""


@pytest.mark.unit
def test_a_branch_is_as_old_as_its_first_commit(tmp_path: Path) -> None:
    """A commit made today does not make a ten-day branch new."""
    repo = forked_repo(tmp_path)
    commit_authored_days_ago(repo, "first.txt", 10)
    commit_authored_days_ago(repo, "latest.txt", 0)
    assert "Days: 10 (RED" in _run(repo, "s1")
